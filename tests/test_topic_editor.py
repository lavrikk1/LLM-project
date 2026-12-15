import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from app import create_app


class EditorStructure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_details = False
        self.editor = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "details":
            self.in_details = True
        if tag == "form" and "topic-edit" in attributes.get("class", "").split():
            self.editor = (self.in_details, attributes.get("id"), attributes["action"])

    def handle_endtag(self, tag):
        if tag == "details":
            self.in_details = False


class TopicEditorTests(unittest.TestCase):
    def test_expanded_editor_is_outside_the_narrow_summary_column(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(
                {
                    "TESTING": True,
                    "DATABASE": str(Path(directory) / "test.sqlite3"),
                    "WTF_CSRF_ENABLED": False,
                }
            )
            client = app.test_client()
            client.post("/topics", data={"name": "Матрицы", "minutes": "20"})
            page = client.get("/").get_data(as_text=True)

        parser = EditorStructure()
        parser.feed(page)
        self.assertEqual(parser.editor, (False, "topic-editor-1", "/exams/1/topics/1/edit"))
        self.assertIn('aria-controls="topic-editor-1"', page)
