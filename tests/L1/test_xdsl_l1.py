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
"""L1 contract tests for the root xDSL JSON dispatcher.

Provision /etc/rdk/conf/xdsl_manager_conf.json on the DUT.
Set RAFT_CONFIG to the rack configuration. The xdsl_env fixture uses shared
backend preparation to reuse or start /usr/bin/xdsl_vl on the remote DUT.
In same-host mode the runner manages startup instead. These tests retain their
custom environment rather than the generic raft marker/raft_env fixture.
Negative link-setter calls use shared
guarded recovery with getSchema readiness; replacement dispatchers use
/etc/rdk/conf/xdsl_manager_conf.json. Do not use custom HAL config overrides
for these recovery-enabled cases.
All DUT commands still use the shared RAFT transport and reporting helpers.

Positive writes require --allow-dut-state-changes. Setters capture original
typed values from getParameters before writing and check them again after
DUT-local rollback. Unsupported snapshot responses fail before mutation.
Use an isolated, out-of-band DUT. Negative cases expect no state change and
do not use automatic rollback. Getter tests use
getParameters and the expected status from the selected API profile.
"""
import json
import os
import shlex

import pytest

from framework.core.configuration import get_settings
from framework.raft.execution import RaftEnvironment, assert_equal, command, field, run

COMPONENT = "xdsl"
pytestmark = [pytest.mark.component(COMPONENT), pytest.mark.L1]

if COMPONENT not in get_settings().components:
    pytest.skip("xDSL component is disabled", allow_module_level=True)


@pytest.fixture
def xdsl_env(request, dut_backend_preparer):
    config = os.environ.get("RAFT_CONFIG")
    if not config:
        pytest.skip("Set RAFT_CONFIG to enable xDSL DUT tests")
    if (hasattr(request.config, "workerinput")
            or request.config.getoption("numprocesses", default=0) not in (None, 0, "0")):
        pytest.fail("xDSL DUT tests require serial execution")
    if os.environ.get("RAFT_BACKEND_MODE") != "same-host":
        dut_backend_preparer(config, COMPONENT)
    return RaftEnvironment(config, COMPONENT)


@pytest.mark.feature(name="dsl_init")
@pytest.mark.hal_case(api="xdsl_hal_init", case_type="valid", case_id=1)
@pytest.mark.dut_write
def test_01_xdsl_hal_init(xdsl_env, request):
    """Call the real C API once on an approved, isolated DUT.

    Requires DUT python3/ctypes and the BSP shared library. Set
    XDSL_HAL_INIT_LIBRARY on the controller to its DUT path. The BSP contract
    defines success as 0 and failure as a negative value. This is not the
    dispatcher's client-readiness init action. No automatic retry or cleanup
    is attempted: process exit does not restore device/line state.
    """
    if not request.config.getoption("--allow-dut-state-changes"):
        pytest.skip("Initialization requires --allow-dut-state-changes")
    library = os.environ.get("XDSL_HAL_INIT_LIBRARY")
    if not library:
        pytest.skip(
            "Set XDSL_HAL_INIT_LIBRARY to the BSP shared-library path on the DUT"
        )
    assert "\0" not in library, "Library path must not contain NUL"
    script = (
        "import ctypes, sys\n"
        "library = ctypes.CDLL(sys.argv[1])\n"
        "initialize = library.xdsl_hal_init\n"
        "initialize.argtypes = []\n"
        "initialize.restype = ctypes.c_int\n"
        "status = initialize()\n"
        "print('status: %d' % status, flush=True)\n"
    )
    result = xdsl_env.run_command_result(
        shlex.join(["python3", "-c", script, library]), timeout=30,
    )
    # Loader errors, missing symbols, crashes and timeouts must not pass.
    assert result["returncode"] == 0, result
    assert field(result["output"], "status") == 0, result
    assert not any(
        line.startswith("error:") for line in result["output"].splitlines()
    ), result


@pytest.mark.feature(name="dsl_get_link_status")
@pytest.mark.hal_case(
    api="xdsl_hal_get_dslLinkStatus", case_type="valid", case_id=1,
)
def test_02_xdsl_hal_get_dsl_link_status(xdsl_env):
    """Call the real no-argument API once, without dispatcher translation.

    Set XDSL_HAL_LIBRARY to the BSP shared-library path on the DUT and
    XDSL_EXPECTED_LINK_STATUS to the independently prepared state (1-6).
    Setting the expected state opts into the assumption that the BSP returns
    DslLinkStatus_t directly; the supplied header does not confirm this.
    Verify that contract before running. DUT python3/ctypes and any required
    HAL/client initialization must already be available. This test neither
    initializes the driver nor changes/restores line state.
    """
    library = os.environ.get("XDSL_HAL_LIBRARY")
    expected_text = os.environ.get("XDSL_EXPECTED_LINK_STATUS")
    if not library:
        pytest.skip("Set XDSL_HAL_LIBRARY to the BSP shared-library path on the DUT")
    if expected_text is None:
        pytest.skip("Set XDSL_EXPECTED_LINK_STATUS after confirming enum returns")
    assert "\0" not in library, "Library path must not contain NUL"
    states = {
        1: "LINK_UP",
        2: "LINK_INITIALIZING",
        3: "LINK_ESTABLISHING",
        4: "LINK_NOSIGNAL",
        5: "LINK_DISABLED",
        6: "LINK_ERROR",
    }
    try:
        expected = int(expected_text)
    except ValueError:
        pytest.fail("XDSL_EXPECTED_LINK_STATUS must be an integer from 1 to 6")
    assert expected in states, "XDSL_EXPECTED_LINK_STATUS must be from 1 to 6"
    script = (
        "import ctypes, sys\n"
        "library = ctypes.CDLL(sys.argv[1])\n"
        "get_status = library.xdsl_hal_get_dslLinkStatus\n"
        "get_status.argtypes = []\n"
        "get_status.restype = ctypes.c_int\n"
        "value = get_status()\n"
        "print('link_status: %d' % value, flush=True)\n"
    )
    result = xdsl_env.run_command_result(
        shlex.join(["python3", "-c", script, library]), timeout=30,
    )
    # Loader errors, missing symbols, crashes and timeouts must not pass.
    assert result["returncode"] == 0, result
    assert not any(
        line.startswith("error:") for line in result["output"].splitlines()
    ), result
    actual = field(result["output"], "link_status")
    assert actual in states, (f"Undocumented link-status value: {actual}", result)
    assert actual == expected, (
        f"Expected {states[expected]}, got {states[actual]}", result,
    )


@pytest.mark.feature(name="dsl_get_line_enable")
@pytest.mark.profile(
    section="xdsl_hal_dslGetLineEnable", groups=("valid", "invalid"),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_03_dsl_get_line_enable(xdsl_env, case_type, params, expected_status):
    """Validate Line Enable through the xDSL JSON getter."""
    assert_equal(
        expected_status, 0 if case_type == "valid" else -1, "Profile status",
    )
    result = run(
        COMPONENT, xdsl_env, "xdsl_hal_dslGetLineEnable",
        parameters_json=json.dumps({"params": params}, separators=(",", ":")),
        infra_recovery=True,
    )
    output = result["output"]
    context = f"{case_type}: params={params!r}; result={result}"
    # Empty/missing names are rejected locally; parameter semantics are checked
    # by the backend. Do not accept a transport failure as a negative API pass.
    locally_invalid = any(not entry.get("name") for entry in params)
    expected_exit = 0 if case_type == "valid" else 2 if locally_invalid else 1
    assert_equal(
        field(output, "status"), expected_status, "API status", context,
    )
    assert_equal(
        result["returncode"], expected_exit, "CLI exit", context,
    )
    replies = [
        line[len("result: "):] for line in output.splitlines()
        if line.startswith("result: ")
    ]
    has_error = any(line.startswith("error:") for line in output.splitlines())
    if locally_invalid:
        assert_equal(len(replies), 0, "No backend response", context)
        assert_equal(has_error, True, "Local validation error", context)
        return

    assert_equal(has_error, False, "No infrastructure/API error", context)
    assert_equal(len(replies), 1, "One backend response", context)
    reply = json.loads(replies[0])
    assert_equal(
        isinstance(reply, dict), True, "Response is a JSON object", context,
    )


@pytest.mark.feature(name="dsl_get_line_standard_used")
@pytest.mark.profile(
    section="xdsl_hal_dslGetLineStandardUsed", groups=("valid", "invalid"),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_04_dsl_get_line_standard_used(xdsl_env, case_type, params, expected_status):
    """Exercise the StandardUsed profile through the read-only JSON getter."""
    assert expected_status == (0 if case_type == "valid" else -1)
    result = run(
        COMPONENT, xdsl_env, "xdsl_hal_dslGetLineStandardUsed",
        parameters_json=json.dumps({"params": params}, separators=(",", ":")),
        infra_recovery=False,
    )
    output = result["output"]
    assert field(output, "status") == expected_status, result
    # Distinguish local validation from backend rejection; a transport error
    # must not count as a passing negative parameter case.
    locally_invalid = any(not entry.get("name") for entry in params)
    expected_exit = 0 if case_type == "valid" else 2 if locally_invalid else 1
    assert result["returncode"] == expected_exit, result
    replies = [
        line[len("result: "):] for line in output.splitlines()
        if line.startswith("result: ")
    ]
    if locally_invalid:
        assert not replies and "error:" in output, result
    else:
        assert len(replies) == 1, result
        assert isinstance(json.loads(replies[0]), dict), result
        assert not any(line.startswith("error:") for line in output.splitlines()), result


@pytest.mark.feature(name="dsl_get_channel_info")
@pytest.mark.profile(
    section="xdsl_hal_dslGetChannelInfo", groups=("valid", "invalid"),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_05_dsl_get_channel_info(xdsl_env, case_type, params, expected_status):
    """Exercise ChannelInfo through JSON, not a direct C output-pointer call.

    Channel instance 1 must exist and instance 99 must not exist on the DUT.
    The boundary case assumes JSON instance 0 is invalid; confirm with the
    BSP contract. Channel fields await a confirmed backend response schema.
    """
    assert expected_status == (0 if case_type == "valid" else -1)
    result = run(
        COMPONENT, xdsl_env, "xdsl_hal_dslGetChannelInfo",
        parameters_json=json.dumps({"params": params}, separators=(",", ":")),
        infra_recovery=False,
    )
    output = result["output"]
    assert field(output, "status") == expected_status, result
    locally_invalid = any(not entry.get("name") for entry in params)
    expected_exit = 0 if case_type == "valid" else 2 if locally_invalid else 1
    assert result["returncode"] == expected_exit, result
    replies = [
        line[len("result: "):] for line in output.splitlines()
        if line.startswith("result: ")
    ]
    if locally_invalid:
        assert "error: invalid API fields or params" in output, result
        assert not replies, result
        return

    # Matching status alone is insufficient: require a backend response,
    # rather than accepting a connection failure or timeout as rejection.
    assert not any(line.startswith("error:") for line in output.splitlines()), result
    assert len(replies) == 1, result
    reply = json.loads(replies[0])
    assert isinstance(reply, dict), result
    assert reply.get("action") in (
        ("getParametersResponse",) if case_type == "valid"
        else ("getParametersResponse", "result")
    ), result


@pytest.mark.feature(name="dsl_get_line_stats")
@pytest.mark.profile(
    section="xdsl_hal_dslGetLineStats", groups=("valid", "invalid"),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_06_dsl_get_line_stats(xdsl_env, case_type, params, expected_status):
    """Exercise the supplied LineStats JSON cases, not a direct C pointer call.

    The valid boundary case requires line instance 2 to exist; instance 99
    must not exist on the selected DUT. Counter fields and values are not
    asserted until the backend response schema is confirmed.
    """
    assert expected_status == (0 if case_type == "valid" else -1)
    result = run(
        COMPONENT, xdsl_env, "xdsl_hal_dslGetLineStats",
        parameters_json=json.dumps({"params": params}, separators=(",", ":")),
        infra_recovery=False,
    )
    output = result["output"]
    assert field(output, "status") == expected_status, result
    locally_invalid = any(not entry.get("name") for entry in params)
    expected_exit = 0 if case_type == "valid" else 2 if locally_invalid else 1
    assert result["returncode"] == expected_exit, result
    replies = [
        line[len("result: "):] for line in output.splitlines()
        if line.startswith("result: ")
    ]
    if locally_invalid:
        assert "error: invalid API fields or params" in output, result
        assert not replies, result
        return

    # Backend-rejected names must produce a structured response, not merely
    # a matching failure status caused by a timeout or connection failure.
    assert not any(line.startswith("error:") for line in output.splitlines()), result
    assert len(replies) == 1, result
    reply = json.loads(replies[0])
    assert isinstance(reply, dict), result
    assert reply.get("action") in (
        ("getParametersResponse",) if case_type == "valid"
        else ("getParametersResponse", "result")
    ), result


@pytest.mark.feature(name="dsl_get_line_info")
@pytest.mark.profile(
    section="xdsl_hal_dslGetLineInfo", groups=("valid", "invalid"),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_07_dsl_get_line_info(xdsl_env, case_type, params, expected_status):
    """Exercise the Line object getter without treating transport errors as rejection."""
    assert expected_status == (0 if case_type == "valid" else -1)
    result = run(
        COMPONENT, xdsl_env, "xdsl_hal_dslGetLineInfo",
        parameters_json=json.dumps({"params": params}, separators=(",", ":")),
        infra_recovery=False,
    )
    output = result["output"]
    assert field(output, "status") == expected_status, result
    locally_invalid = any(not entry.get("name") for entry in params)
    expected_exit = 0 if case_type == "valid" else 2 if locally_invalid else 1
    assert result["returncode"] == expected_exit, result
    replies = [
        line[len("result: "):] for line in output.splitlines()
        if line.startswith("result: ")
    ]
    if locally_invalid:
        assert not replies and "error:" in output, result
    else:
        # A generic HAL/transport error is not evidence of backend rejection.
        assert not any(line.startswith("error:") for line in output.splitlines()), result
        assert len(replies) == 1, result
        assert isinstance(json.loads(replies[0]), dict), result


@pytest.mark.feature(name="ptm_get_link_info")
@pytest.mark.profile(
    section="xtm_hal_getLinkInfo", groups=("valid", "invalid"),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_08_xtm_get_link_info(xdsl_env, case_type, params, expected_status):
    """Read PTM link information and reject a nonexistent link instance."""
    assert expected_status == (0 if case_type == "valid" else -1)
    result = run(
        COMPONENT, xdsl_env, "xtm_hal_getLinkInfo",
        parameters_json=json.dumps({"params": params}, separators=(",", ":")),
        infra_recovery=False,
    )
    output = result["output"]
    assert field(output, "status") == expected_status, result
    locally_invalid = any(not entry.get("name") for entry in params)
    expected_exit = 0 if case_type == "valid" else 2 if locally_invalid else 1
    assert result["returncode"] == expected_exit, result
    if locally_invalid:
        assert "error: invalid API fields or params" in output, result
        assert not any(line.startswith("result:") for line in output.splitlines()), result
        return
    # A transport/protocol failure is not evidence of invalid-instance rejection.
    assert not any(line.startswith("error:") for line in output.splitlines()), result
    replies = [
        line[len("result: "):] for line in output.splitlines()
        if line.startswith("result: ")
    ]
    assert len(replies) == 1, result
    assert isinstance(json.loads(replies[0]), dict), result


@pytest.mark.feature(name="atm_get_link_info")
@pytest.mark.profile(
    section="atm_hal_getLinkInfo", groups=("valid", "invalid"),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_09_atm_get_link_info(xdsl_env, case_type, params, expected_status):
    """Read ATM link information; distinguish local and backend rejection."""
    assert expected_status == (0 if case_type == "valid" else -1)
    result = run(
        COMPONENT, xdsl_env, "atm_hal_getLinkInfo",
        parameters_json=json.dumps({"params": params}, separators=(",", ":")),
        infra_recovery=False,
    )
    output = result["output"]
    assert field(output, "status") == expected_status, result
    locally_invalid = any(not entry.get("name") for entry in params)
    expected_exit = 0 if case_type == "valid" else 2 if locally_invalid else 1
    assert result["returncode"] == expected_exit, result
    replies = [
        line[len("result: "):] for line in output.splitlines()
        if line.startswith("result: ")
    ]
    if locally_invalid:
        # The dispatcher validates the entire batch before backend submission.
        assert "error: invalid API fields or params" in output, result
        assert not replies, result
        return

    if case_type == "invalid":
        assert "HAL initialization, transport or response failure" not in output, (
            "Cannot verify ATM backend rejection: the dispatcher conflates "
            "rejection with infrastructure/protocol failures and discards "
            "the backend result",
            result,
        )
    else:
        assert not any(line.startswith("error:") for line in output.splitlines()), result
    assert len(replies) == 1, result
    assert isinstance(json.loads(replies[0]), dict), result


@pytest.mark.feature(name="ptm_get_link_info_param")
@pytest.mark.profile(
    section="xtm_hal_getLinkInfoParam", groups=("valid", "invalid"),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_10_xtm_get_link_info_param(xdsl_env, case_type, params, expected_status):
    _exercise_link_getter(
        xdsl_env, case_type, params, expected_status, "xtm_hal_getLinkInfoParam",
    )


@pytest.mark.feature(name="ptm_get_link_stats")
@pytest.mark.profile(
    section="xtm_hal_getLinkStats", groups=("valid", "invalid"),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_11_xtm_get_link_stats(xdsl_env, case_type, params, expected_status):
    _exercise_link_getter(
        xdsl_env, case_type, params, expected_status, "xtm_hal_getLinkStats",
    )


@pytest.mark.feature(name="atm_get_link_stats")
@pytest.mark.profile(
    section="atm_hal_getLinkStats", groups=("valid", "invalid"),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_12_atm_get_link_stats(xdsl_env, case_type, params, expected_status):
    _exercise_link_getter(
        xdsl_env, case_type, params, expected_status, "atm_hal_getLinkStats",
    )


def _exercise_link_getter(env, case_type, params, expected_status, api):
    """Verify JSON outcomes, not unconfirmed C mappings or counter fields."""
    assert expected_status == (0 if case_type == "valid" else -1)
    result = run(
        COMPONENT, env, api,
        parameters_json=json.dumps({"params": params}, separators=(",", ":")),
        infra_recovery=False,
    )
    local = any(not entry.get("name") for entry in params)
    assert field(result["output"], "status") == expected_status, result
    assert result["returncode"] == (
        0 if case_type == "valid" else 2 if local else 1
    ), result
    if local:
        assert "error: invalid API fields or params" in result["output"], result
        assert not any(
            line.startswith("result:") for line in result["output"].splitlines()
        ), result
    else:
        _link_backend_reply(result, "getParametersResponse")


def _link_backend_reply(result, action):
    output = result["output"]
    assert not any(line.startswith("error:") for line in output.splitlines()), (
        "Expected a structured backend response, not an infrastructure failure. "
        "The current dispatcher discards explicit setter rejection responses.",
        result,
    )
    replies = [
        line[len("result: "):] for line in output.splitlines()
        if line.startswith("result: ")
    ]
    assert len(replies) == 1, result
    reply = json.loads(replies[0])
    assert isinstance(reply, dict), result
    failed_getter = (
        action == "getParametersResponse"
        and result["returncode"] == 1
        and field(output, "status") == -1
    )
    allowed_actions = (
        ("getParametersResponse", "result") if failed_getter else (action,)
    )
    assert reply.get("action") in allowed_actions, result


@pytest.mark.dut_write
@pytest.mark.feature(name="ptm_set_link_info_param")
@pytest.mark.profile(
    section="xtm_hal_setLinkInfoParam", groups=("valid", "invalid"),
    inputs={"payload": "payload"},
    expected={"expected_status": "expected_status"},
)
def test_13_xtm_set_link_info_param(
    xdsl_env, request, case_type, payload, expected_status,
):
    _exercise_link_setter(
        xdsl_env, request, case_type, payload, expected_status,
        "xtm_hal_setLinkInfoParam",
    )


@pytest.mark.dut_write
@pytest.mark.feature(name="atm_set_link_info_param")
@pytest.mark.profile(
    section="atm_hal_setLinkInfoParam", groups=("valid", "invalid"),
    inputs={"payload": "payload"},
    expected={"expected_status": "expected_status"},
)
def test_14_atm_set_link_info_param(
    xdsl_env, request, case_type, payload, expected_status,
):
    _exercise_link_setter(
        xdsl_env, request, case_type, payload, expected_status,
        "atm_hal_setLinkInfoParam",
    )


def _exercise_link_setter(
    env, request, case_type, payload, expected_status, api,
):
    """Run only on an approved isolated DUT with out-of-band management.

    Backend-negative names assume instance 99 does not exist. Malformed JSON
    is intentionally passed unchanged. Never retry a possibly sent setter.
    Positive cases capture original values and verify restoration readback.
    """
    if not request.config.getoption("--allow-dut-state-changes"):
        pytest.skip("Link setters require --allow-dut-state-changes")
    assert expected_status == (0 if case_type == "valid" else -1)
    # These fixed profile templates use single-quote delimiters so malformed
    # wire JSON can be represented without nested quote escaping. This is not
    # a general JSON repair step; only these curated templates use this format.
    payload = payload.replace("'", chr(34))
    malformed = False
    try:
        params = json.loads(payload)["params"]
    except json.JSONDecodeError:
        malformed = True
        params = []

    if case_type == "valid":
        restore = _capture_link_enable(env, params, api)
        assert {p["name"]: p["type"] for p in params} == {
            p["name"]: p["type"] for p in restore
        }, "Restore parameters must match all written names and types"
        from framework.raft.execution import emit

        set_command = command(COMPONENT, api, parameters_json=payload)
        restore_command = command(
            COMPONENT, api,
            parameters_json=json.dumps({"params": restore}, separators=(",", ":")),
        )
        emit("INPUT", {"api": api, "payload": {"params": params}}, "info")
        emit("COMMAND", set_command, "info")
        result = env.run_command_with_restore(
            set_command, restore_command,
            timeout=30,
        )
        assert _capture_link_enable(env, restore, api) == restore, (
            "Link setter restoration readback does not match the original state"
        )
        emit("RESPONSE", {
            "api": api,
            "returncode": result["returncode"],
            "output": result["output"],
        }, "info")
        assert result["returncode"] == 0, result
        assert field(result["output"], "status") == expected_status, result
        _link_backend_reply(result, "result")
        return

    local = malformed or any(
        set(entry) != {"name", "type", "value"}
        or not entry.get("name")
        or (entry.get("type") == "boolean" and type(entry.get("value")) is not bool)
        or (entry.get("type") == "string" and not isinstance(entry.get("value"), str))
        for entry in params
    )
    result = run(
        COMPONENT, env, api, parameters_json=payload,
        infra_recovery=True,
    )
    assert field(result["output"], "status") == expected_status, result
    assert result["returncode"] == (2 if local else 1), result
    if local:
        expected_error = (
            "error: expected a JSON object" if malformed
            else "error: invalid API fields or params"
        )
        assert expected_error in result["output"], result
        assert not any(
            line.startswith("result:") for line in result["output"].splitlines()
        ), result
    else:
        # Do not count the dispatcher's generic failure as proven rejection.
        _link_backend_reply(result, "result")


def _reject(env, payload, api="setParameters"):
    result = run(
        COMPONENT, env, api, parameters_json=payload,
        infra_recovery=False,
    )
    assert result["returncode"] == 2, result
    assert field(result["output"], "status") == -1, result
    assert "error:" in result["output"], result
    assert "result:" not in result["output"], result


@pytest.mark.dut_write
@pytest.mark.feature(name="dsl_set_line_enable")
@pytest.mark.profile(
    section="xdsl_hal_dslSetLineEnable",
    groups=("valid", "invalid"),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_15_dsl_set_line_enable(xdsl_env, request, case_type, params, expected_status):
    """Exercise Line Enable writes on an isolated DUT with out-of-band access."""
    if not request.config.getoption("--allow-dut-state-changes"):
        pytest.skip("Line Enable writes require --allow-dut-state-changes")
    restore = (
        _capture_line_enable(xdsl_env, params) if case_type == "valid" else None
    )
    _exercise_set_parameters(
        xdsl_env, case_type, params, expected_status,
        api="xdsl_hal_dslSetLineEnable", restore_params=restore,
    )
    if restore is not None:
        assert _capture_line_enable(xdsl_env, restore) == restore, (
            "Line Enable restoration readback does not match the original state"
        )


@pytest.mark.dut_write
@pytest.mark.feature(name="dsl_set_line_enable_data_gathering")
@pytest.mark.profile(
    section="xdsl_hal_dslSetLineEnableDataGathering",
    groups=("valid", "invalid"),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_16_dsl_set_line_enable_data_gathering(
    xdsl_env, case_type, params, expected_status,
):
    """Capture original values and verify restoration after positive writes."""
    _exercise_set_parameters(
        xdsl_env, case_type, params, expected_status,
        api="xdsl_hal_dslSetLineEnableDataGathering",
    )


def _capture_line_enable(env, params):
    """Fail closed unless every requested line has a typed boolean snapshot.

    Supported response contract: getParametersResponse with a params array of
    name/type/value entries. Never coerce strings or integers into booleans.
    A different BSP response format must be explicitly reviewed before use.
    """
    assert isinstance(params, list) and 1 <= len(params) <= 64
    names = []
    for entry in params:
        assert isinstance(entry, dict)
        name = entry.get("name")
        assert (
            isinstance(name, str) and name.startswith("Device.DSL.Line.")
            and name.endswith(".Enable") and "\0" not in name
        ), "Snapshot is restricted to DSL Line Enable parameters"
        assert entry.get("type") == "boolean"
        assert type(entry.get("value")) is bool
        assert name not in names, "Duplicate snapshot parameter"
        names.append(name)
    result = run(
        COMPONENT, env, "xdsl_hal_dslGetLineEnable",
        parameters_json=json.dumps(
            {"params": [{"name": name} for name in names]}, separators=(",", ":"),
        ),
        infra_recovery=False,
    )
    assert result["returncode"] == 0, ("Line Enable snapshot CLI failed", result)
    assert field(result["output"], "status") == 0, result
    assert not any(
        line.startswith("error:") for line in result["output"].splitlines()
    ), result
    replies = [
        line[len("result: "):] for line in result["output"].splitlines()
        if line.startswith("result: ")
    ]
    assert len(replies) == 1, "Expected exactly one Line Enable snapshot response"
    reply = json.loads(replies[0])
    assert isinstance(reply, dict) and reply.get("action") == "getParametersResponse"
    returned = reply.get("params")
    assert isinstance(returned, list) and len(returned) == len(names), (
        "Unsupported getter response: expected matching typed boolean params"
    )
    captured = {}
    for entry in returned:
        assert isinstance(entry, dict)
        name = entry.get("name")
        assert isinstance(name, str) and name in names and name not in captured
        assert entry.get("type") == "boolean" and type(entry.get("value")) is bool, (
            "Snapshot requires a boolean type and a JSON boolean value"
        )
        captured[name] = {"name": name, "type": "boolean", "value": entry["value"]}
    assert set(captured) == set(names), "Snapshot parameter names do not match"
    return [captured[name] for name in names]


def _capture_link_enable(env, params, setter_api):
    """Snapshot Enable using the paired JSON getter, as for DSL Line Enable.

    These names select JSON command aliases, not direct BSP C calls. Only
    writable Enable fields are saved; read-only link Status is not restored.
    """
    getter_api, prefix = {
        "xtm_hal_setLinkInfoParam": (
            "xtm_hal_getLinkInfoParam", "Device.PTM.Link.",
        ),
        "atm_hal_setLinkInfoParam": (
            "atm_hal_getLinkInfo", "Device.ATM.Link.",
        ),
    }[setter_api]
    assert isinstance(params, list) and 1 <= len(params) <= 64
    for entry in params:
        assert isinstance(entry, dict)
        name = entry.get("name")
        assert (
            isinstance(name, str) and name.startswith(prefix)
            and name.endswith(".Enable") and "\0" not in name
        ), "Snapshot is restricted to the matching link Enable parameters"
        instance = name[len(prefix):-len(".Enable")]
        assert instance.isascii() and instance.isdigit() and int(instance) > 0
        assert entry.get("type") == "boolean"
        assert type(entry.get("value")) is bool
    return _capture_setter_params(env, params, getter_api=getter_api)


def _capture_setter_params(env, params, *, getter_api="getParameters"):
    """Snapshot exact typed fields; unsupported getter schemas fail closed."""
    assert isinstance(params, list) and 1 <= len(params) <= 64
    validators = {
        "boolean": lambda value: type(value) is bool,
        "string": lambda value: isinstance(value, str) and "\0" not in value,
        "int": lambda value: type(value) is int and -(2 ** 31) <= value < 2 ** 31,
        "unsignedInt": lambda value: type(value) is int and 0 <= value < 2 ** 32,
    }
    requested = {}
    for entry in params:
        assert isinstance(entry, dict) and set(entry) == {"name", "type", "value"}
        name, kind = entry["name"], entry["type"]
        assert isinstance(name, str) and "\0" not in name
        assert name.startswith(("Device.DSL.", "Device.ATM.", "Device.PTM."))
        assert len(name) > 11 and name not in requested
        assert isinstance(kind, str) and kind in validators
        assert validators[kind](entry["value"]), "Invalid setter value type"
        requested[name] = kind
    result = run(
        COMPONENT, env, getter_api,
        parameters_json=json.dumps(
            {"params": [{"name": name} for name in requested]},
            separators=(",", ":"),
        ),
        infra_recovery=False,
    )
    assert result["returncode"] == 0, ("Setter snapshot CLI failed", result)
    assert field(result["output"], "status") == 0, result
    _link_backend_reply(result, "getParametersResponse")
    reply = json.loads(next(
        line[len("result: "):] for line in result["output"].splitlines()
        if line.startswith("result: ")
    ))
    returned = reply.get("params")
    assert isinstance(returned, list) and len(returned) == len(requested), (
        "Unsupported snapshot response: expected matching typed params"
    )
    captured = {}
    for entry in returned:
        assert isinstance(entry, dict)
        name = entry.get("name")
        assert isinstance(name, str) and name in requested and name not in captured
        kind = requested[name]
        assert entry.get("type") == kind and "value" in entry
        assert validators[kind](entry["value"]), "Snapshot value type mismatch"
        captured[name] = {"name": name, "type": kind, "value": entry["value"]}
    assert set(captured) == set(requested)
    return [captured[name] for name in requested]


def _exercise_set_parameters(
    xdsl_env, case_type, params, expected_status, *, api, restore_params=None,
):
    """Check setter results without accepting infrastructure errors as rejection."""
    from framework.raft.execution import emit

    assert expected_status == (0 if case_type == "valid" else -1)
    payload = json.dumps({"params": params}, separators=(",", ":"))
    if case_type == "valid":
        restore = (
            restore_params if restore_params is not None
            else _capture_setter_params(xdsl_env, params)
        )
        assert {p["name"]: p["type"] for p in params} == {
            p["name"]: p["type"] for p in restore
        }, "Restore parameters must match all written names and types"
        set_command = command(COMPONENT, api, parameters_json=payload)
        restore_command = command(
            COMPONENT, api,
            parameters_json=json.dumps({"params": restore}, separators=(",", ":")),
        )
        emit("INPUT", {"api": api, "payload": {"params": params}}, "info")
        emit("COMMAND", set_command, "info")
        emit("RESTORE", {
            "state": "planned",
            "command": restore_command,
            "method": "DUT-local rollback",
            "scheduled_after_seconds": 32,
        }, "info")
        try:
            result = xdsl_env.run_command_with_restore(
                set_command, restore_command, timeout=30,
            )
        except Exception:
            emit(
                "RESTORE",
                "Setter/rollback execution failed; inspect the failure details",
                "error",
            )
            raise
        if restore_params is None:
            assert _capture_setter_params(xdsl_env, restore) == restore, (
                "Setter restoration readback does not match the original state"
            )
        emit("RESPONSE", {
            "api": api,
            "returncode": result["returncode"],
            "output": result["output"],
        }, "info")
        emit(
            "RESTORE",
            "DUT-local rollback completed with exit code 0 and status: 0; "
            "value readback is checked separately where supported",
            "complete",
        )
        assert result["returncode"] == 0, result
        assert field(result["output"], "status") == expected_status, result
        replies = [
            line[len("result: "):] for line in result["output"].splitlines()
            if line.startswith("result: ")
        ]
        assert len(replies) == 1, result
        assert isinstance(json.loads(replies[0]), dict), result
        return

    # Missing fields and boolean/string mismatches are rejected before sending.
    # A string-typed "abc" is structurally valid; its parameter-specific type
    # must instead be checked by the backend, as must a nonexistent line.
    locally_invalid = any(
        set(entry) != {"name", "type", "value"}
        or not entry.get("name")
        or (entry.get("type") == "boolean" and type(entry.get("value")) is not bool)
        for entry in params
    )
    if locally_invalid:
        _reject(xdsl_env, payload, api)
        return

    result = run(
        COMPONENT, xdsl_env, api,
        parameters_json=payload, infra_recovery=False,
    )
    assert result["returncode"] == 1, result
    assert field(result["output"], "status") == expected_status, result
    assert "HAL initialization, transport or response failure" not in result["output"], (
        "Cannot verify backend rejection: the dispatcher conflates rejection "
        "with infrastructure/protocol failures and discards the backend result",
        result,
    )
    # Until the backend response schema is confirmed, do not guess an enum
    # field. Require structured evidence rather than accepting status -1 alone.
    replies = [
        line[len("result: "):] for line in result["output"].splitlines()
        if line.startswith("result: ")
    ]
    assert len(replies) == 1, result
    assert isinstance(json.loads(replies[0]), dict), result


@pytest.mark.feature(name="dsl_get_channel_stats")
@pytest.mark.profile(
    section="xdsl_hal_dslGetChannelStats", groups=("valid", "invalid"),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_17_dsl_get_channel_stats(xdsl_env, case_type, params, expected_status):
    """Read ChannelStats through JSON, not a direct C output-pointer call.

    Channel instance 1 must exist and instance 99 must not exist on the DUT.
    Require structured backend replies for semantic rejection; empty/missing
    names are rejected locally. Counter fields await a confirmed BSP schema.
    """
    _exercise_link_getter(
        xdsl_env, case_type, params, expected_status, "xdsl_hal_dslGetChannelStats",
    )


@pytest.mark.feature(name="dsl_get_line_test_params")
@pytest.mark.profile(
    section="xdsl_hal_dslGetLineTestParams", groups=("valid", "invalid"),
    inputs={"params": "params"},
    expected={"expected_status": "expected_status"},
)
def test_18_dsl_get_line_test_params(xdsl_env, case_type, params, expected_status):
    """Read TestParams through JSON, not a direct C output-pointer call.

    Line 1 TestParams must be supported; line 99 must not exist. The supplied
    negative line 2 case requires its TestParams path to be unsupported on the
    selected DUT; line 2 is not universally invalid. Empty/missing names must
    fail locally, while semantic negatives require structured backend replies.
    TestParams fields await a confirmed BSP response schema.
    """
    _exercise_link_getter(
        xdsl_env, case_type, params, expected_status, "xdsl_hal_dslGetLineTestParams",
    )


@pytest.mark.dut_write
@pytest.mark.feature(name="atm_subscribe_status_event")
@pytest.mark.profile(
    section="atm_hal_subscribeStatusEvent", groups=("valid", "invalid"),
    inputs={"params": "params"}, expected={"expected_status": "expected_status"},
)
def test_19_atm_subscribe_status_event(xdsl_env, request, case_type, params, expected_status):
    _exercise_subscription(
        xdsl_env, request, "ATM", case_type, params, expected_status,
        "atm_hal_subscribeStatusEvent",
    )


@pytest.mark.dut_write
@pytest.mark.feature(name="ptm_subscribe_status_event")
@pytest.mark.profile(
    section="ptm_hal_subscribeStatusEvent", groups=("valid", "invalid"),
    inputs={"params": "params"}, expected={"expected_status": "expected_status"},
)
def test_20_ptm_subscribe_status_event(xdsl_env, request, case_type, params, expected_status):
    _exercise_subscription(
        xdsl_env, request, "PTM", case_type, params, expected_status,
        "ptm_hal_subscribeStatusEvent",
    )


def _exercise_subscription(env, request, technology, case_type, params, expected_status, api):
    """Observe a real server event; this does not prove a C HAL mapping.

    Start a fresh dispatcher before the session. Only the first selected
    positive subscription is attempted; later positives in this session skip.
    Send profile params unchanged and require a matching event with a nonempty
    string value, not a particular state transition. Profile paths must be
    BSP-confirmed; they are not confirmation of ATM/PTM backend mapping.
    Arrange an out-of-band event during the ten-second receive window.
    No automatic link toggle is attempted. Use an isolated DUT and manually
    restore any external stimulus/registration: disconnect is not unsubscribe.
    The vendor helper's own blocking duration is not documented.
    """
    assert expected_status == (0 if case_type == "valid" else -1)
    if case_type == "valid":
        if not request.config.getoption("--allow-dut-state-changes"):
            pytest.skip("Subscriptions require --allow-dut-state-changes")
        assert isinstance(params, list) and len(params) == 1
        assert isinstance(params[0], dict)
        name = params[0].get("name")
        assert isinstance(name, str) and name and "\0" not in name
        if getattr(request.session, "_xdsl_subscription_attempted", False):
            pytest.skip(
                f"Run {technology} separately on a fresh dispatcher: "
                "a positive subscription was already attempted in this session"
            )
        # Reserve before sending: even a failed attempt can consume the
        # dispatcher's single subscription slot.
        request.session._xdsl_subscription_attempted = True
    result = run(
        COMPONENT, env, api,
        parameters_json=json.dumps({"params": params}, separators=(",", ":")),
        timeout_seconds=45, infra_recovery=False,
    )
    assert field(result["output"], "status") == expected_status, result
    assert result["returncode"] == (0 if case_type == "valid" else 2), result
    if case_type == "invalid":
        assert "error: invalid subscription fields or params" in result["output"], result
        assert "result:" not in result["output"], result
        return
    _link_backend_reply(result, "publishEvent")
    event = json.loads(next(
        line[len("result: "):] for line in result["output"].splitlines()
        if line.startswith("result: ")
    ))
    assert event.get("module") == "xdslhal" and event.get("version") == "0.0.1", result
    assert isinstance(event.get("reqId"), str) and event["reqId"].isascii()
    assert event["reqId"].isdigit(), result
    assert isinstance(event.get("params"), list), result
    assert any(
        isinstance(entry, dict)
        and entry.get("name") == name
        and isinstance(entry.get("value"), str)
        and bool(entry["value"])
        for entry in event["params"]
    ), result
