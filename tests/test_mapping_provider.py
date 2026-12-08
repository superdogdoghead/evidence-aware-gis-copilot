import os
import unittest
from unittest.mock import Mock, patch

from mapping_provider import CATALOGUE, MappingError, MappingProvider, build_request, decode, mock_transport, unpack, validate


class MappingProviderTests(unittest.TestCase):
    def test_exact_fictional_preview_and_consent(self):
        provider = MappingProvider()
        token = provider.issue()
        with self.assertRaises(MappingError):
            provider.preview({"token": token, "metadata": {"source": "private values"}})
        with self.assertRaises(MappingError):
            provider.preview({"token": "private-upload"})
        preview = provider.preview({"token": token})
        payload = decode(preview["body"])
        prompt = decode(payload["input"])
        self.assertEqual(preview["body"].encode(), build_request())
        self.assertEqual(prompt["field_catalogue"], CATALOGUE)
        self.assertFalse(any(key in prompt for key in ("filename", "features", "geometry", "coordinates", "results")))
        args = {"token": token, "digest": preview["digest"], "approved": True}
        with self.assertRaises(MappingError):
            provider.submit(args | {"approved": False})
        with self.assertRaises(MappingError):
            provider.submit(args | {"digest": "changed"})
        self.assertEqual(len(provider.submit(args)["proposal"]["suggestions"]), 7)
        with self.assertRaises(MappingError):
            provider.submit(args)

    def test_provider_failure_structured_constraints_and_no_retries(self):
        for status in (429, 503):
            with self.assertRaisesRegex(MappingError, str(status)):
                unpack(status, b"")
        with self.assertRaises(MappingError):
            unpack(200, b'{"a":1,"a":2}')
        result = unpack(*mock_transport(b""))
        row = next(item for item in result["suggestions"] if item["candidate_role"] == "existing")
        for change in ({"candidate_unit": "MWh/a"}, {"field": "private_id"}, {"candidate_role": "intensity"},
                       {"reason": "<script>alert(1)</script>"}, {"status": "ambiguous"}):
            with self.assertRaises(MappingError):
                validate({"dataset_type": "building", "suggestions": [row | change]})
        live = MappingProvider("gemini", verified_free_tier=True)
        live.transport = Mock(return_value=(503, b""))
        with patch.dict(os.environ, {"GEMINI_API_KEY": "fictional-test-credential"}), \
                patch("mapping_provider.monotonic", return_value=100.0) as clock:
            request = {"token": live.issue()}
            first = live.preview(request)
            approved = request | {"digest": first["digest"], "approved": True}
            with self.assertRaisesRegex(MappingError, "503"):
                live.submit(approved)
            clock.return_value += 1
            refreshed = live.preview(request)
            self.assertNotEqual(first["digest"], refreshed["digest"])
            with self.assertRaisesRegex(MappingError, "preview changed or expired"):
                live.submit(approved)
            with self.assertRaisesRegex(MappingError, "already been attempted"):
                live.submit(approved | {"digest": refreshed["digest"]})
        live.transport.assert_called_once_with(build_request())


if __name__ == "__main__":
    unittest.main()
