from copy import deepcopy
from uuid import UUID

from django.test import RequestFactory, SimpleTestCase
from jsonschema.exceptions import ValidationError

from apps.core.api.contracts import (
    get_request_media,
    get_response_media,
    load_contract_fixture,
    load_openapi,
    validate_openapi_document,
    validate_request_payload,
    validate_response_payload,
)

from apps.core.api.responses import (
    api_error,
    api_success,
)


class APIContractTests(SimpleTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.document = load_openapi()

    def setUp(self):
        self.factory = RequestFactory()

    def test_openapi_document_is_valid(self):
        self.assertEqual(
            self.document["openapi"],
            "3.1.0",
        )

        validate_openapi_document(
            self.document
        )

    def test_required_api_operations(self):
        expected = {
            ("/datasets/", "get"),
            ("/extractions/", "post"),
            ("/jobs/{id}/", "get"),
            ("/queries/preview/", "post"),
            ("/dashboards/", "post"),
            ("/dashboards/{id}/", "get"),
            ("/dashboards/{id}/", "patch"),
        }

        actual = set()

        methods = {
            "get",
            "post",
            "put",
            "patch",
            "delete",
            "head",
            "options",
            "trace",
        }

        for path, definition in (
            self.document["paths"].items()
        ):
            for method in definition:
                if method in methods:
                    actual.add(
                        (path, method)
                    )

        self.assertSetEqual(
            actual,
            expected,
        )

        self.assertEqual(
            self.document["servers"][0]["url"],
            "/api/v1",
        )

    def test_operation_examples_match_schema(self):
        example_count = 0

        for path, definition in (
            self.document["paths"].items()
        ):
            for method in (
                "get",
                "post",
                "patch",
            ):
                operation = definition.get(
                    method
                )

                if operation is None:
                    continue

                if "requestBody" in operation:
                    media = get_request_media(
                        self.document,
                        path,
                        method,
                    )

                    if "example" in media:
                        with self.subTest(
                            path=path,
                            method=method,
                            kind="request",
                        ):
                            validate_request_payload(
                                self.document,
                                path,
                                method,
                                media["example"],
                            )

                            example_count += 1

                for status in (
                    operation["responses"]
                ):
                    media = get_response_media(
                        self.document,
                        path,
                        method,
                        status,
                    )

                    if "example" not in media:
                        continue

                    with self.subTest(
                        path=path,
                        method=method,
                        status=status,
                    ):
                        validate_response_payload(
                            self.document,
                            path,
                            method,
                            status,
                            media["example"],
                        )

                        example_count += 1

        self.assertGreater(
            example_count,
            0,
        )

    def test_dataset_fixture_matches_schema(self):
        dataset = load_contract_fixture(
            "dataset-v1.json"
        )

        payload = {
            "count": 1,
            "page": 1,
            "page_size": 20,
            "results": [dataset],
        }

        validate_response_payload(
            self.document,
            "/datasets/",
            "get",
            200,
            payload,
        )

    def test_query_fixture_matches_schema(self):
        payload = load_contract_fixture(
            "query-v1.json"
        )

        validate_request_payload(
            self.document,
            "/queries/preview/",
            "post",
            payload,
        )

    def test_error_fixture_matches_schema(self):
        payload = load_contract_fixture(
            "errors-v1.json"
        )

        validate_response_payload(
            self.document,
            "/datasets/",
            "get",
            400,
            payload,
        )

    def test_runtime_errors_match_schema(self):
        expected_statuses = {
            400,
            401,
            403,
            404,
            405,
            409,
            422,
            429,
            500,
            503,
        }

        checked_statuses = set()

        for path, definition in (
            self.document["paths"].items()
        ):
            for method in (
                "get",
                "post",
                "patch",
            ):
                operation = definition.get(
                    method
                )

                if operation is None:
                    continue

                for status in expected_statuses:
                    if str(status) not in (
                        operation["responses"]
                    ):
                        continue

                    with self.subTest(
                        path=path,
                        method=method,
                        status=status,
                    ):
                        request = self.factory.get(
                            "/api/v1/test/"
                        )

                        response = api_error(
                            request,
                            status=status,
                        )

                        payload = __import__(
                            "json"
                        ).loads(
                            response.content
                        )

                        validate_response_payload(
                            self.document,
                            path,
                            method,
                            status,
                            payload,
                        )

                        self.assertEqual(
                            response.status_code,
                            status,
                        )

                        self.assertEqual(
                            payload["error"]["request_id"],
                            response["X-Request-ID"],
                        )

                        self.assertEqual(
                            UUID(
                                response["X-Request-ID"]
                            ).version,
                            4,
                        )

                        checked_statuses.add(
                            status
                        )

        self.assertSetEqual(
            checked_statuses,
            expected_statuses,
        )

    def test_invalid_error_payload_rejected(self):
        fixture = load_contract_fixture(
            "errors-v1.json"
        )

        missing_request_id = deepcopy(
            fixture
        )

        del missing_request_id["error"]["request_id"]

        invalid_request_id = deepcopy(
            fixture
        )

        invalid_request_id["error"][
            "request_id"
        ] = "invalid-uuid"

        for payload in (
            missing_request_id,
            invalid_request_id,
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(
                    ValidationError
                ):
                    validate_response_payload(
                        self.document,
                        "/datasets/",
                        "get",
                        400,
                        payload,
                    )

    def test_extraction_success_response(self):
        media = get_response_media(
            self.document,
            "/extractions/",
            "post",
            202,
        )

        request = self.factory.post(
            "/api/v1/extractions/"
        )

        response = api_success(
            request,
            media["example"],
            status=202,
        )

        payload = __import__(
            "json"
        ).loads(
            response.content
        )

        validate_response_payload(
            self.document,
            "/extractions/",
            "post",
            202,
            payload,
        )

        self.assertEqual(
            response.status_code,
            202,
        )

        self.assertNotIn(
            "success",
            payload,
        )

        self.assertNotIn(
            "data",
            payload,
        )

        self.assertEqual(
            payload["status"],
            "queued",
        )