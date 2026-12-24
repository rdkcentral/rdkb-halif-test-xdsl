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
"""Root xDSL JSON-only CLI integration.

Backend preparation and L1 link-setter recovery use getParameters to read
Device.DSL.Line.1.Enable without writing device parameters. Restarted
dispatchers use the built-in default HAL config.
"""
from dataclasses import replace
import shlex

from framework.core.configuration import make_component


API_ACTIONS = {
    "xdsl_hal_dslGetLineEnable": "getParameters",
    "xdsl_hal_dslGetLineStandardUsed": "getParameters",
    "xdsl_hal_dslGetChannelInfo": "getParameters",
    "xdsl_hal_dslGetChannelStats": "getParameters",
    "xdsl_hal_dslGetLineStats": "getParameters",
    "xdsl_hal_dslGetLineTestParams": "getParameters",
    "xdsl_hal_dslGetLineInfo": "getParameters",
    "xdsl_hal_dslSetLineEnable": "setParameters",
    "xdsl_hal_dslSetLineEnableDataGathering": "setParameters",
    "xtm_hal_getLinkInfoParam": "getParameters",
    "xtm_hal_getLinkStats": "getParameters",
    "atm_hal_getLinkStats": "getParameters",
    "atm_hal_getLinkInfo": "getParameters",
    "xtm_hal_getLinkInfo": "getParameters",
    "xtm_hal_setLinkInfoParam": "setParameters",
    "atm_hal_setLinkInfoParam": "setParameters",
    # Existing JSON test routes, not proof of equivalent BSP C HAL calls.
    "atm_hal_subscribeStatusEvent": "subscribeEvent",
    "ptm_hal_subscribeStatusEvent": "subscribeEvent",
}


def build_command(component, api, parameters_json=None, *, parameters=None,
                  output_pointer=None, timeout_seconds=None):
    action = API_ACTIONS.get(api, api)
    if action not in ("getParameters", "setParameters", "subscribeEvent", "getSchema"):
        raise ValueError("Unsupported xDSL JSON action")
    if parameters or output_pointer is not None:
        raise ValueError("xDSL requires parameters_json, not flat fields or pointers")
    # Shared backend preparation invokes the readiness API without a payload.
    if (
        parameters_json is None
        and api == component.options.get("readiness_api")
        and parameters is None
        and output_pointer is None
    ):
        parameters_json = component.options.get("readiness_parameters_json")
    if not isinstance(parameters_json, str) or not parameters_json or "\0" in parameters_json:
        raise ValueError("xDSL requires nonempty JSON text without literal NUL")
    # Timeout is enforced by the RAFT transport, not an unsupported CLI flag.
    return shlex.join([
        component.cli, "--component=xdsl", f"--socket={component.socket_path}",
        f"--action={action}",
        f"--json={parameters_json}",
    ])


def create_component(controller_root):
    component = make_component(
        "xdsl", controller_root, selector="--xdsl-api", magic=0x584C5631,
        readiness_api="getParameters",
        options={
            "readiness_parameters_json": (
                '{"params":[{"name":"Device.DSL.Line.1.Enable"}]}'
            ),
            "readiness_timeout_seconds": 20,
            "readiness_attempts": 3,
            # Use the default HAL config for framework-managed startup/recovery.
            "launch_unset_env": ["XDSL_JSON_HAL_CONFIG"],
        },
    )
    return replace(component, command_builder=build_command)

