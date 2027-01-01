# If not stated otherwise in this file or this component's LICENSE file the
# following copyright and licenses apply:
#
# Copyright 2026 RDK Management
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Profile-driven L2 DSL, PTM, and ATM Enable round trips on an isolated real DUT.

Requires RAFT_CONFIG, serial execution, out-of-band management, and explicit
--allow-dut-state-changes approval. The backend must expose typed boolean
getParametersResponse entries and support immediate setting readback.
"""
import json
import shlex
import uuid

import pytest

from framework.core.configuration import get_settings
from framework.raft.execution import command, field, run
from framework.reports.reporting import emit


COMPONENT = "xdsl"
GET_API = "xdsl_hal_dslGetLineEnable"
SET_API = "xdsl_hal_dslSetLineEnable"

pytestmark = [
    pytest.mark.component(COMPONENT),
    pytest.mark.L2,
    pytest.mark.raft,
    pytest.mark.dut_write,
    pytest.mark.requires_apis("getParameters", "setParameters"),
]

if COMPONENT not in get_settings().components:
    pytest.skip("xDSL component is disabled", allow_module_level=True)


def _payload(params):
    return json.dumps({"params": params}, separators=(",", ":"))


def _logged_check(label, callback):
    """Report validation without changing its exception or pass/fail semantics."""
    try:
        value = callback()
    except Exception as exc:
        emit("CHECK", f"FAIL | {label} | {exc}", "error")
        raise
    emit("CHECK", f"PASS | {label}")
    return value


def _check_values(label, expected, actual):
    detail = (
        f"{label} | Expected: {json.dumps(expected, sort_keys=True)}"
        f" | Actual: {json.dumps(actual, sort_keys=True)}"
    )
    if actual != expected:
        emit("CHECK", "FAIL | " + detail, "error")
        raise AssertionError(detail)
    emit("CHECK", "PASS | " + detail)


def _successful_reply(result, expected_action):
    """Require CLI success and one structured backend response."""
    assert result["returncode"] == 0, result
    assert field(result["output"], "status") == 0, result
    assert not any(
        line.startswith("error:")
        for line in result["output"].splitlines()
    ), result

    replies = [
        json.loads(line[len("result: "):])
        for line in result["output"].splitlines()
        if line.startswith("result: ")
    ]
    assert len(replies) == 1, result
    reply = replies[0]
    assert isinstance(reply, dict), reply
    assert reply.get("action") == expected_action, reply
    return reply


def _boolean_values(result, names):
    """Fail closed unless the getter returns the exact typed boolean fields."""
    reply = _successful_reply(result, "getParametersResponse")
    entries = reply.get("params")
    assert isinstance(entries, list) and len(entries) == len(names), reply

    values = {}
    for entry in entries:
        assert isinstance(entry, dict), reply
        name = entry.get("name")
        assert isinstance(name, str) and name in names, reply
        assert name not in values, ("Duplicate returned parameter", reply)
        assert entry.get("type") == "boolean", reply
        assert type(entry.get("value")) is bool, reply
        values[name] = entry["value"]

    assert set(values) == set(names), reply
    return values


def _get_values(env, names, get_api):
    result = run(
        COMPONENT, env, get_api,
        parameters_json=_payload([{"name": name} for name in names]),
        infra_recovery=False,
    )
    return _boolean_values(result, names)


def _enable_round_trip(
    raft_env, request, case_type, params, expected_status,
    *, set_api, get_api, prefix,
):
    """GET original -> SET -> GET -> RESTORE -> GET original."""
    if not request.config.getoption("--allow-dut-state-changes"):
        pytest.skip("Requires --allow-dut-state-changes")

    assert case_type == "valid"
    assert expected_status == 0
    assert isinstance(params, list) and 1 <= len(params) <= 64

    targets = {}
    for entry in params:
        assert isinstance(entry, dict)
        assert set(entry) == {"name", "type", "value"}
        name = entry["name"]
        assert isinstance(name, str) and "\0" not in name
        suffix = ".Enable"
        assert name.startswith(prefix) and name.endswith(suffix)
        instance = name[len(prefix):-len(suffix)]
        assert instance.isascii() and instance.isdigit() and int(instance) > 0
        assert name not in targets, "Duplicate profile parameter"
        assert entry["type"] == "boolean"
        assert type(entry["value"]) is bool
        targets[name] = entry["value"]

    names = list(targets)

    # An unreadable snapshot must fail before any write.
    emit("STEP", "1/5 | Read original value")
    original = _logged_check(
        "Original getter response validated",
        lambda: _get_values(raft_env, names, get_api),
    )
    emit("CHECK", "PASS | Original value saved: " + json.dumps(original))
    restore_params = [
        {"name": name, "type": "boolean", "value": original[name]}
        for name in names
    ]
    set_command = command(
        COMPONENT, set_api, parameters_json=_payload(params),
    )
    get_command = command(
        COMPONENT, get_api,
        parameters_json=_payload([{"name": name} for name in names]),
    )
    restore_command = command(
        COMPONENT, set_api, parameters_json=_payload(restore_params),
    )
    marker = "__XDSL_L2_READBACK_" + uuid.uuid4().hex + "__"

    # Capture post-set readback before rollback; never retry an ambiguous SET.
    operation = (
        f"{set_command} && "
        f"printf '%s\\n' {shlex.quote(marker)} && "
        f"{get_command}"
    )

    # Arm detached DUT-local restoration before mutation. The helper verifies
    # rollback completion and blocks later execution if cleanup is unverified.
    emit("STEP", "2/5 | Set requested value")
    emit("INPUT", {"api": set_api, "payload": {"params": params}})
    emit("COMMAND", set_command)
    emit("RESTORE", "Protected rollback is armed before mutation; SET/readback "
         "responses below are captured output reported after the helper returns")
    try:
        result = raft_env.run_command_with_restore(
            operation, restore_command, timeout=30,
        )
    except Exception as exc:
        emit("CHECK", f"FAIL | Protected operation/restoration unverified | {exc}", "error")
        raise

    parts = result["output"].replace("\r\n", "\n").split(marker + "\n")
    if len(parts) == 2:
        setter_output, getter_output = parts
        emit("RESPONSE", setter_output)
    else:
        emit("RESPONSE", result["output"])
        emit("CHECK", "FAIL | Could not separate SET and readback capture; "
             "restoration will still be verified", "error")

    emit("STEP", "3/5 | Verify value after SET (captured output)")
    emit("INPUT", {"api": get_api, "payload": {
        "params": [{"name": name} for name in names],
    }})
    emit("COMMAND", get_command)
    if len(parts) == 2:
        emit("RESPONSE", getter_output)
    else:
        emit("CHECK", "Readback response unavailable as a separate capture", "error")

    emit("STEP", "4/5 | Restore original value (helper completed)")
    emit("RESTORE", {"targets": original, "command": restore_command})
    emit("CHECK", "PASS | Protected rollback helper reported restoration success; "
         "raw restore response is not exposed")

    # Verify restoration before assertions on the intermediate captured output.
    emit("STEP", "5/5 | Verify restored value")
    restored = _logged_check(
        "Restoration getter response validated",
        lambda: _get_values(raft_env, names, get_api),
    )
    _check_values("Original state restored", original, restored)

    def validate_capture():
        assert result["returncode"] == 0, result
        assert len(parts) == 2, result

    _logged_check("Protected SET/readback capture completed", validate_capture)

    _logged_check(
        "Setter accepted the request",
        lambda: _successful_reply(
            {"returncode": 0, "output": setter_output}, "result",
        ),
    )
    actual = _logged_check(
        "Post-SET getter response validated",
        lambda: _boolean_values(
            {"returncode": 0, "output": getter_output}, names,
        ),
    )
    _check_values("Post-SET readback", targets, actual)
    emit("CHECK", "PASS | SET, readback, and restoration verified")


@pytest.mark.feature(name="dsl_line_enable_round_trip")
@pytest.mark.profile(
    section=SET_API, groups=("valid",),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_01_dsl_line_enable_round_trip(
    raft_env, request, case_type, params, expected_status,
):
    _enable_round_trip(
        raft_env, request, case_type, params, expected_status,
        set_api=SET_API, get_api=GET_API, prefix="Device.DSL.Line.",
    )


def _link_payload_params(payload):
    """Decode the existing L1-compatible single-quoted profile representation."""
    assert isinstance(payload, str), "Expected a profile payload string"
    decoded = json.loads(payload.replace("'", '"'))
    assert isinstance(decoded, dict) and set(decoded) == {"params"}, decoded
    return decoded["params"]


@pytest.mark.feature(name="ptm_link_enable_round_trip")
@pytest.mark.profile(
    section="xtm_hal_setLinkInfoParam", groups=("valid",),
    inputs={"payload": "payload"},
    expected={"expected_status": "expected_status"},
)
def test_02_ptm_link_enable_round_trip(
    raft_env, request, case_type, payload, expected_status,
):
    _enable_round_trip(
        raft_env, request, case_type, _link_payload_params(payload), expected_status,
        set_api="xtm_hal_setLinkInfoParam", get_api="xtm_hal_getLinkInfoParam",
        prefix="Device.PTM.Link.",
    )


@pytest.mark.feature(name="atm_link_enable_round_trip")
@pytest.mark.profile(
    section="atm_hal_setLinkInfoParam", groups=("valid",),
    inputs={"payload": "payload"},
    expected={"expected_status": "expected_status"},
)
def test_03_atm_link_enable_round_trip(
    raft_env, request, case_type, payload, expected_status,
):
    _enable_round_trip(
        raft_env, request, case_type, _link_payload_params(payload), expected_status,
        set_api="atm_hal_setLinkInfoParam", get_api="atm_hal_getLinkInfo",
        prefix="Device.ATM.Link.",
    )
