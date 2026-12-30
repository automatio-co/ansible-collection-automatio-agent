# Copyright (c) 2026 Automatio
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Calls to the Automatio API."""

from __future__ import annotations

import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote

from ansible.module_utils.basic import env_fallback
from ansible.module_utils.common.text.converters import to_native, to_text
from ansible.module_utils.urls import open_url

BASE_URL = "https://automatio.ai/api/v1"
KEYS_URL = "https://automatio.ai/integrations?tab=api-keys"
AGENT = "ansible-automatio-agent/1.0.0"
MAX_TRIES = 3


class AutomatioError(Exception):
    """A refused or failed call. The message says what to do about it."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def auth_argument_spec():
    return dict(
        api_key=dict(type="str", no_log=True, fallback=(env_fallback, ["AUTOMATIO_API_KEY"])),
        request_timeout=dict(type="int", default=90),
    )


def _object(raw):
    try:
        body = json.loads(to_text(raw))
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def _refusal(status, body, key):
    body = body or {}
    said = body.get("error") if isinstance(body.get("error"), str) else "The call was refused."
    remedy = body.get("remedy") if isinstance(body.get("remedy"), dict) else {}
    fix = [part for part in (remedy.get("action"), remedy.get("url")) if isinstance(part, str)]
    message = " ".join(["Automatio (%s): %s" % (status, said)] + fix)
    return AutomatioError(message.replace(key, "********"), status)


def _pause(status, headers, attempt, repeatable):
    """Seconds before the next try, or None. A call that costs credits is repeated only after a 429."""
    if attempt >= MAX_TRIES:
        return None
    if status is None or status >= 500:
        return attempt if repeatable else None
    if status != 429:
        return None
    try:
        return min(max(int(headers.get("Retry-After", "")), 0), 60)
    except (TypeError, ValueError):
        return attempt


class AutomatioClient:
    """The calls of this collection. Redirects are not followed, so the key goes to automatio.ai only."""

    def __init__(self, params, sleep=time.sleep):
        key = (params.get("api_key") or "").strip()
        if not key or not (key.isascii() and key.isprintable()):
            raise AutomatioError(
                "The Automatio API key is missing or damaged. Set api_key or the environment variable "
                "AUTOMATIO_API_KEY. Create a key at %s." % KEYS_URL
            )
        self._key = key
        self._headers = {
            "Authorization": "Bearer %s" % key,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        self._timeout = params.get("request_timeout") or 90
        self._sleep = sleep

    def request(self, method, path, body=None, repeatable=True):
        data = None if body is None else json.dumps(body)
        attempt = 0
        while True:
            attempt += 1
            status, headers, answer, failure = None, {}, None, None
            try:
                response = open_url(
                    BASE_URL + path,
                    method=method,
                    data=data,
                    headers=self._headers,
                    timeout=self._timeout,
                    http_agent=AGENT,
                    follow_redirects="none",
                )
                status, answer = response.getcode(), _object(response.read())
            except HTTPError as error:
                status, headers = error.code, error.headers or {}
                try:
                    answer = _object(error.read())
                except (AttributeError, OSError):
                    answer = None
            except (URLError, OSError) as error:
                failure = AutomatioError("Could not reach Automatio: %s" % to_native(getattr(error, "reason", error)))
            if status is not None and 200 <= status < 300:
                if answer is None:
                    raise AutomatioError("Automatio returned an answer in an unexpected shape.", status)
                return answer
            pause = _pause(status, headers, attempt, repeatable)
            if pause is None:
                raise failure or _refusal(status, answer, self._key)
            self._sleep(pause)

    def start_task(self, goal, idempotency_key, conversation_id=None, model=None):
        """Start a task. The same idempotency key again returns the same task and starts no second one."""
        body = dict(goal=goal, idempotencyKey=idempotency_key, conversationId=conversation_id, model=model)
        return self.request("POST", "/agent", dict((name, value) for name, value in body.items() if value))

    def get_task(self, job_id):
        return self.request("GET", "/agent/%s" % quote(job_id, safe=""))

    def tool(self, name, params):
        """Run one data tool. Returns its data and the credits the call cost."""
        body = dict((key, value) for key, value in params.items() if value is not None)
        answer = self.request("POST", "/tools/%s" % name, body, repeatable=False)
        data = answer.get("data")
        if answer.get("success") is False or not isinstance(data, dict):
            said = answer.get("error")
            raise AutomatioError(said if isinstance(said, str) else "Automatio returned an answer without data.")
        charge = answer.get("automatio") if isinstance(answer.get("automatio"), dict) else {}
        return data, charge.get("credits_charged")


def task_result(task):
    """A task as the modules return it."""
    waiting = task.get("awaitingInput") if isinstance(task.get("awaitingInput"), dict) else {}
    question = waiting.get("input") or waiting.get("approval") or waiting.get("kind")
    return dict(
        job_id=task.get("jobId"),
        status=task.get("status"),
        result=task.get("result"),
        stopped_early=task.get("stoppedEarly"),
        result_withheld=task.get("resultWithheld"),
        credits_spent=task.get("creditsSpent"),
        model=task.get("model"),
        question=question if question is None or isinstance(question, str) else json.dumps(question),
    )
