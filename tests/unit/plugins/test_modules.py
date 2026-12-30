# Copyright (c) 2026 Automatio
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Every module, run in this process against a stand-in for the API."""

from __future__ import annotations

import io
import json
from urllib.error import HTTPError, URLError

import pytest

from ansible.module_utils import basic
from ansible.module_utils.common.text.converters import to_bytes

from ansible_collections.automatio.agent.plugins.module_utils import api
from ansible_collections.automatio.agent.plugins.modules import (
    task,
    task_info,
    web_page,
    web_screenshot,
    web_search,
)

KEY = "a-made-up-key"


class Answer:
    def __init__(self, status, body):
        self.status, self.body = status, body

    def getcode(self):
        return self.status

    def read(self):
        return json.dumps(self.body).encode()


class Api:
    """Answers with what the test queued, and keeps every call."""

    def __init__(self):
        self.calls, self.queue, self.pauses = [], [], []

    def __call__(self, url, **options):
        self.calls.append((options["method"], url, json.loads(options["data"]) if options["data"] else None, options))
        status, body, headers = self.queue.pop(0)
        if status is None:
            raise URLError("connection refused")
        if status >= 300:
            raise HTTPError(url, status, "refused", headers, io.BytesIO(json.dumps(body).encode()))
        return Answer(status, body)

    def add(self, status, body=None, headers=None):
        self.queue.append((status, body, headers or {}))


@pytest.fixture
def fake(monkeypatch):
    stand_in = Api()
    monkeypatch.setattr(api, "open_url", stand_in)
    monkeypatch.setattr(api.time, "sleep", stand_in.pauses.append)
    monkeypatch.setattr(api.AutomatioClient.__init__, "__defaults__", (stand_in.pauses.append,))
    monkeypatch.setattr(task.wait_for_end, "__defaults__", (stand_in.pauses.append, clock()))
    monkeypatch.delenv("AUTOMATIO_API_KEY", raising=False)
    return stand_in


def clock():
    """A clock that moves four seconds with every look."""
    state = {"now": 0}

    def now():
        state["now"] += 4
        return state["now"]

    return now


def run(module, monkeypatch, capsys, check=False, **params):
    params = dict(params, _ansible_check_mode=check, _ansible_remote_tmp="/tmp", _ansible_keep_remote_files=False)
    monkeypatch.setattr(basic, "_ANSIBLE_ARGS", to_bytes(json.dumps({"ANSIBLE_MODULE_ARGS": params})))
    if hasattr(basic, "_ANSIBLE_PROFILE"):
        monkeypatch.setattr(basic, "_ANSIBLE_PROFILE", "legacy")
    with pytest.raises(SystemExit):
        module.main()
    return json.loads(capsys.readouterr().out)


def ended(**more):
    return dict(dict(jobId="job1", status="completed", result="Done.", stoppedEarly=None, creditsSpent=12), **more)


def test_task_waits_and_returns_the_answer(fake, monkeypatch, capsys):
    fake.add(202, {"jobId": "job1", "status": "running", "model": "some/model"})
    fake.add(200, {"jobId": "job1", "status": "running", "creditsSpent": 1})
    fake.add(200, ended(model="some/model"))
    got = run(task, monkeypatch, capsys, goal="Say done", api_key=KEY, idempotency_key="k1")
    assert (got["changed"], got["result"], got["credits_spent"], got["status"]) == (True, "Done.", 12, "completed")
    assert fake.calls[0][:3] == ("POST", "https://automatio.ai/api/v1/agent", {"goal": "Say done", "idempotencyKey": "k1"})
    assert fake.calls[1][1].endswith("/agent/job1")
    assert fake.calls[0][3]["headers"]["Authorization"] == "Bearer " + KEY
    assert fake.calls[0][3]["follow_redirects"] == "none"


def test_task_without_a_key_of_its_own_gets_a_new_one_each_time(fake, monkeypatch, capsys):
    for number in (1, 2):
        fake.add(202, {"jobId": "job%s" % number, "status": "running"})
        run(task, monkeypatch, capsys, goal="Say done", api_key=KEY, wait=False)
    keys = [call[2]["idempotencyKey"] for call in fake.calls]
    assert len(set(keys)) == 2


def test_task_in_check_mode_calls_nothing(fake, monkeypatch, capsys):
    got = run(task, monkeypatch, capsys, check=True, goal="Say done", api_key=KEY)
    assert got["changed"] is True
    assert fake.calls == []


@pytest.mark.parametrize(
    "answer, words",
    [
        (ended(status="failed", result=None), "status failed"),
        (ended(status="cancelled", result=None), "status cancelled"),
        (ended(status="awaiting_input", result=None, awaitingInput={"input": "Which region?"}), "Which region?"),
    ],
)
def test_task_that_did_not_complete_fails(fake, monkeypatch, capsys, answer, words):
    fake.add(202, {"jobId": "job1", "status": "running"})
    fake.add(200, answer)
    got = run(task, monkeypatch, capsys, goal="Say done", api_key=KEY)
    assert got["failed"] is True
    assert words in got["msg"]
    assert got["job_id"] == "job1"


def test_task_that_runs_too_long_fails_and_names_the_job(fake, monkeypatch, capsys):
    fake.add(202, {"jobId": "job1", "status": "running"})
    for _look in range(9):
        fake.add(200, {"jobId": "job1", "status": "running"})
    got = run(task, monkeypatch, capsys, goal="Say done", api_key=KEY, timeout=10)
    assert got["failed"] is True
    assert "still runs after 10 seconds" in got["msg"]
    assert got["job_id"] == "job1"


def test_task_that_stopped_early_warns(fake, monkeypatch, capsys):
    fake.add(202, {"jobId": "job1", "status": "running"})
    fake.add(200, ended(stoppedEarly="credit_limit"))
    got = run(task, monkeypatch, capsys, goal="Say done", api_key=KEY)
    assert got["stopped_early"] == "credit_limit"
    assert "credit_limit" in str(got["warnings"])


def test_task_info_reads_without_a_change(fake, monkeypatch, capsys):
    fake.add(200, ended())
    got = run(task_info, monkeypatch, capsys, job_id="a/b", api_key=KEY)
    assert (got["changed"], got["result"]) == (False, "Done.")
    assert fake.calls[0][1].endswith("/agent/a%2Fb")


def test_web_search(fake, monkeypatch, capsys):
    result = {"title": "T", "url": "https://example.com", "description": "D", "content": ""}
    fake.add(200, {"success": True, "data": {"results": [result]}, "automatio": {"credits_charged": 1}})
    got = run(web_search, monkeypatch, capsys, query="q", language="en", api_key=KEY)
    assert got["results"] == [{"title": "T", "url": "https://example.com", "description": "D"}]
    assert got["credits_charged"] == 1
    assert fake.calls[0][2] == {"query": "q", "language": "en"}


def test_web_page(fake, monkeypatch, capsys):
    fake.add(200, {"success": True, "data": {"url": "u", "title": "T", "content": "# T"}, "automatio": {"credits_charged": 1}})
    got = run(web_page, monkeypatch, capsys, url="https://example.com", api_key=KEY)
    assert (got["content"], got["truncated"], got["changed"]) == ("# T", False, False)


def test_web_screenshot(fake, monkeypatch, capsys):
    fake.add(200, {"success": True, "data": {"screenshotUrl": "https://example.com/s.png"}, "automatio": {"credits_charged": 2}})
    got = run(web_screenshot, monkeypatch, capsys, url="https://example.com", device="mobile", full_page=True, api_key=KEY)
    assert got["screenshot_url"] == "https://example.com/s.png"
    assert fake.calls[0][2] == {"url": "https://example.com", "device": "mobile", "fullPage": True}


def test_no_key(fake, monkeypatch, capsys):
    got = run(web_page, monkeypatch, capsys, url="https://example.com")
    assert "AUTOMATIO_API_KEY" in got["msg"]
    assert fake.calls == []


def test_the_key_comes_from_the_environment(fake, monkeypatch, capsys):
    monkeypatch.setenv("AUTOMATIO_API_KEY", KEY)
    fake.add(200, ended())
    assert run(task_info, monkeypatch, capsys, job_id="job1")["status"] == "completed"


def test_a_refusal_says_what_to_do_without_the_key(fake, monkeypatch, capsys):
    remedy = {"action": "Add credits.", "url": "https://automatio.ai/pricing"}
    fake.add(402, {"error": "No credits left for %s." % KEY, "remedy": remedy})
    got = run(web_page, monkeypatch, capsys, url="https://example.com", api_key=KEY)
    assert (got["failed"], got["http_status"]) == (True, 402)
    assert "Add credits. https://automatio.ai/pricing" in got["msg"]
    # Newer Ansible also gets the list of values to hide from the module, so only the text is looked at here.
    assert KEY not in got["msg"]


def test_a_paid_call_is_repeated_only_after_429(fake, monkeypatch, capsys):
    fake.add(429, {"error": "slow down"}, {"Retry-After": "7"})
    fake.add(500, {"error": "it broke"})
    got = run(web_page, monkeypatch, capsys, url="https://example.com", api_key=KEY)
    assert "it broke" in got["msg"]
    assert (len(fake.calls), fake.pauses) == (2, [7])


def test_reading_a_task_survives_a_lost_connection(fake, monkeypatch, capsys):
    fake.add(None)
    fake.add(200, ended())
    assert run(task_info, monkeypatch, capsys, job_id="job1", api_key=KEY)["result"] == "Done."


def test_no_connection_at_all(fake, monkeypatch, capsys):
    for _try in range(3):
        fake.add(None)
    got = run(task_info, monkeypatch, capsys, job_id="job1", api_key=KEY)
    assert "Could not reach Automatio: connection refused" in got["msg"]
