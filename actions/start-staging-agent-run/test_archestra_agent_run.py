import io
import json
import unittest
import urllib.error
import urllib.parse
from unittest import mock

import archestra_agent_run as agent_run

RUN_ID = "7248944d-f3bd-4ca7-9d30-db94838a32a3"
ENV = {
    "BASE_URL": "https://backend.example/",
    "PUBLIC_URL": "https://frontend.example",
    "SERVICE_ACCOUNT_ID": "bc380351-61cb-43ae-ba53-37d2b185ae5b",
    "AGENT_ID": "agent-1",
    "ACTIONS_ID_TOKEN_REQUEST_URL": "https://token.actions.example/request?x=1",
    "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "request-token",
}


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class StartRunTest(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.answers = [{"value": "oidc"}, {"access_token": "archestra"}, {"taskId": RUN_ID}]
        patcher = mock.patch.object(agent_run.urllib.request, "urlopen", side_effect=self.urlopen)
        patcher.start()
        self.addCleanup(patcher.stop)

    def urlopen(self, request, timeout):
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return Response(json.dumps(answer).encode())

    def test_trades_the_oidc_token_and_starts_the_run(self):
        with mock.patch("builtins.print"):
            url = agent_run.start_run(ENV, message="hello")

        self.assertEqual(url, f"https://frontend.example/chat/runs/{RUN_ID}")
        oidc, exchange, start = self.requests
        self.assertEqual(oidc.full_url, "https://token.actions.example/request?x=1&audience=https%3A%2F%2Ffrontend.example")
        self.assertEqual(oidc.get_header("Authorization"), "Bearer request-token")
        self.assertEqual(exchange.full_url, "https://backend.example/api/workload-identity/token")
        form = urllib.parse.parse_qs(exchange.data.decode())
        self.assertEqual(form["subject_token"], ["oidc"])
        self.assertEqual(form["service_account_id"], [ENV["SERVICE_ACCOUNT_ID"]])
        self.assertEqual(start.full_url, "https://backend.example/api/agents/agent-1/runs")
        self.assertEqual(start.get_header("Authorization"), "archestra")
        self.assertEqual(json.loads(start.data), {"message": "hello"})

    def test_masks_both_tokens(self):
        with mock.patch("builtins.print") as printed:
            agent_run.start_run(ENV, message="hello")
        self.assertEqual([call.args[0] for call in printed.call_args_list],
                         ["::add-mask::oidc", "::add-mask::archestra"])

    def test_needs_the_id_token_permission(self):
        env = {k: v for k, v in ENV.items() if not k.startswith("ACTIONS_ID_TOKEN")}
        with self.assertRaisesRegex(agent_run.Failure, "id-token: write"):
            agent_run.start_run(env, message="hello")

    def test_reports_the_reason_of_a_refused_exchange(self):
        body = json.dumps({"error": "invalid_grant", "error_description": "workflow not trusted"}).encode()
        self.answers[1] = urllib.error.HTTPError("u", 400, "Bad Request", {}, io.BytesIO(body))
        with mock.patch("builtins.print"), self.assertRaisesRegex(
                agent_run.Failure, "HTTP 400: invalid_grant: workflow not trusted"):
            agent_run.start_run(ENV, message="hello")

    def test_rejects_an_answer_without_a_run_id(self):
        self.answers[2] = {"taskId": "not-a-uuid"}
        with mock.patch("builtins.print"), self.assertRaisesRegex(agent_run.Failure, "no run id"):
            agent_run.start_run(ENV, message="hello")


if __name__ == "__main__":
    unittest.main()
