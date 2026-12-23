"""Facebook: the page's token stays out of web addresses, which end up in error messages."""
from core import uploader


def test_the_token_is_never_in_the_address(monkeypatch):
    asked = {}

    class Reply:
        status_code = 200
        json = staticmethod(lambda: {"name": "My page"})

    monkeypatch.setattr(uploader.requests, "get", lambda url, **kw: asked.update(kw, url=url) or Reply)
    assert uploader.test_connection({"fb_page_id": "1", "fb_page_token": "SECRET"}, {"upload": {}}) == "My page"
    assert "SECRET" in str(asked.pop("headers")) and "SECRET" not in str(asked)
