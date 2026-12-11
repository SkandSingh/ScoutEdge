import asyncio
import unittest

from app.pdf_parser import PDFExtractionError, extract_text_and_links
from app.rate_limit import SlidingWindowRateLimiter, client_key


class PdfAndRateLimitTests(unittest.TestCase):
    def test_invalid_pdf_is_reported_as_a_safe_validation_error(self):
        with self.assertRaises(PDFExtractionError):
            extract_text_and_links(b"not a PDF")

    def test_rate_limiter_blocks_after_limit(self):
        async def run_test():
            limiter = SlidingWindowRateLimiter()
            return [await limiter.allow("client", 2) for _ in range(3)]

        self.assertEqual(asyncio.run(run_test()), [True, True, False])

    def test_client_key_prefers_forwarded_client_address(self):
        self.assertEqual(client_key("203.0.113.10, 10.0.0.1", "127.0.0.1"), "203.0.113.10")


if __name__ == "__main__":
    unittest.main()
