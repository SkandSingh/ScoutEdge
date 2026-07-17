import re

import fitz

# Matches full URLs (with scheme or "www."), plus bare "domain.com/path"
# text for the platforms we care about -- resumes very often write
# "linkedin.com/in/name" or "github.com/name" with no scheme at all.
_KNOWN_DOMAINS = (
    r"github|codeforces|codewars|topcoder|leetcode|hackerrank|linkedin"
)
URL_REGEX = re.compile(
    r"(https?://[^\s)>\]]+)"
    r"|(www\.[^\s)>\]]+)"
    rf"|(\b(?:{_KNOWN_DOMAINS})\.com/[^\s)>\]]+)",
    re.IGNORECASE,
)


def extract_text_and_links(pdf_bytes: bytes) -> tuple[str, list[str]]:
    """Extract full text plus every URL in the PDF.

    Covers both embedded link annotations (a hoverable word/icon whose
    display text isn't the URL) and plain-text URLs typed directly into
    the resume, so a link isn't missed just because it's hidden behind
    hover text.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        text_parts = []
        urls: set[str] = set()

        for page in doc:
            text_parts.append(page.get_text())
            for link in page.get_links():
                uri = link.get("uri")
                if uri:
                    urls.add(uri.strip())

        full_text = "\n".join(text_parts)
        for match in URL_REGEX.finditer(full_text):
            url = match.group(0).rstrip(").,;:")
            urls.add(url)

        return full_text, sorted(urls)
    finally:
        doc.close()
