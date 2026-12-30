# Copyright (c) 2026 Automatio
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations


class ModuleDocFragment:
    DOCUMENTATION = r"""
options:
  api_key:
    description:
      - The Automatio API key. Create one at U(https://automatio.ai/integrations?tab=api-keys).
      - When this is not set, the module reads the environment variable E(AUTOMATIO_API_KEY) on the host it runs on.
    type: str
  request_timeout:
    description:
      - Seconds to wait for one answer of the API.
    type: int
    default: 90
notes:
  - The module talks to C(https://automatio.ai) and changes nothing on the host. Run it once with C(delegate_to=localhost)
    or C(run_once=true), so that a play over many hosts does not pay for the same call many times.
  - Every call that ran costs credits. The RV(ignore:credits_charged) or RV(ignore:credits_spent) of each answer says how many.
"""
