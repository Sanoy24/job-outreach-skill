import contextlib
import html
import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "job-outreach" / "scripts"))
import form_fields
from form_fields import Field, Form

GREENHOUSE = {"title": "Platform Engineer", "questions": [
    {"label": "Resume/CV", "required": True, "fields": [{"type": "input_file"}, {"type": "textarea"}]},
    {"label": "Cover Letter", "required": False, "fields": [{"type": "input_file"}, {"type": "textarea"}]}],
    "location_questions": [{"label": "Latitude", "required": True, "fields": [{"type": "input_hidden"}]}]}
ASHBY = {"data": {"jobPosting": {"title": "Engineer", "applicationForm": {"sections": [{"fieldEntries": [
    {"field": {"title": "Name", "type": "String"}, "isRequired": True},
    {"field": {"title": "Cover letter", "type": "File"}, "isRequired": True}]}]}}}}
WORKABLE = [{"name": "Details", "fields": [{"label": "Cover letter", "type": "paragraph", "required": True}]}]
RECRUITEE = {"offer": {"title": "Engineer", "options_cv": "required", "options_cover_letter": "off",
                       "options_phone": "optional", "open_questions": [
                           {"kind": "infobox", "body": "<p>Please <b>do not use AI tools</b> here.</p>", "required": False}]}}
CARD = html.escape(json.dumps({"fields": [{"type": "textarea", "text": "Why us?", "required": True}]}))
LEVER = (f'<title>Ferncroft - Engineer</title><input name="name" required><input type="hidden" value="{CARD}" '
         'name="cards[1][baseTemplate]"><textarea name="comments" placeholder="Add a cover letter or anything else">')


class ReadTest(unittest.TestCase):
    def read(self, url, data=None, page=""):
        self.calls = []

        def get_json(link, body=None):
            self.calls.append((link, body))
            return data

        def get_page(link):
            self.calls.append((link, None))
            return link, page
        return form_fields.read_form(url, get_json, get_page)

    def test_greenhouse(self):
        for url in ("https://job-boards.eu.greenhouse.io/ferncroft/jobs/42?gh_src=x",
                    "https://boards.greenhouse.io/embed/job_app?for=ferncroft&token=42"):
            form = self.read(url, GREENHOUSE)
            self.assertIn("/boards/ferncroft/jobs/42?questions=true", self.calls[0][0])
            self.assertEqual(form_fields.cover_letter(form), ("optional", "file or long text"))
            self.assertNotIn("Latitude", [f.label for f in form.fields])

    def test_ashby(self):
        form = self.read("https://jobs.ashbyhq.com/ferncroft/ab-12/application", ASHBY)
        self.assertEqual(self.calls[0][1]["variables"], {"org": "ferncroft", "id": "ab-12"})
        self.assertEqual(form_fields.cover_letter(form), ("required", "file"))

    def test_ashby_company_with_a_space(self):
        asked = []
        form_fields.read_form("https://jobs.ashbyhq.com/Fern%20Croft/ab-12", lambda url, body=None: asked.append(body) or ASHBY,
                              lambda url: "")
        self.assertEqual(asked[0]["variables"]["org"], "Fern Croft")

    def test_closed_ashby_posting(self):
        with self.assertRaises(form_fields.Unreadable):
            self.read("https://jobs.ashbyhq.com/ferncroft/ab-12", {"data": {"jobPosting": None}})

    def test_workable(self):
        for url in ("https://apply.workable.com/j/0C7FFAEE7C", "https://apply.workable.com/ferncroft/j/0C7FFAEE7C/apply/"):
            form = self.read(url, WORKABLE)
            self.assertIn("/jobs/0C7FFAEE7C/form", self.calls[0][0])
            self.assertEqual(form_fields.cover_letter(form), ("required", "long text"))

    def test_recruitee(self):
        form = self.read("https://ferncroft.recruitee.com/o/engineer", RECRUITEE)
        self.assertEqual(form_fields.cover_letter(form), ("none", ""))
        self.assertIn(Field("Phone", "text", False), form.fields)
        self.assertEqual(form_fields.notices(form), ["Please do not use AI tools here."])

    def test_lever(self):
        form = self.read("https://jobs.lever.co/ferncroft/ab-12", page=LEVER)
        self.assertEqual(self.calls[0][0], "https://jobs.lever.co/ferncroft/ab-12/apply")
        self.assertEqual(form.title, "Ferncroft - Engineer")
        self.assertIn(Field("Why us?", "long text", True), form.fields)
        self.assertEqual(form_fields.cover_letter(form), ("optional", "long text"))

    def test_other_sites_are_not_guessed(self):
        for url in ("https://ats.rippling.com/jobboard/jobs/1", "https://jobs.lever.co/ferncroft", "not a link"):
            with self.assertRaises(form_fields.Unreadable):
                self.read(url)


class AnswerTest(unittest.TestCase):
    def test_cover_letter_wording(self):
        for label in ("Cover Letter", "Covering letter", "Motivation letter", "Letter of motivation", "Anschreiben"):
            self.assertEqual(form_fields.cover_letter(Form("", "", [Field(label, "file", False)]))[0], "optional", label)
        for label in ("What motivates you?", "Discover your strengths", "Upload a letter of recommendation"):
            self.assertEqual(form_fields.cover_letter(Form("", "", [Field(label, "file", False)]))[0], "none", label)

    def test_ai_notices(self):
        def flagged(label):
            return bool(form_fields.notices(Form("", "", [Field(label, "note", False)])))
        for label in ("Please do not use AI tools when completing this application.", "I agree to use only my own words.",
                      "Answers generated by AI may disqualify your application."):
            self.assertTrue(flagged(label), label)
        for label in ("Describe your use of AI tools.", "We may use AI notetakers in interviews.",
                      "Have you shipped AI-assisted features? If not, say why.", "Do you have experience with AI?"):
            self.assertFalse(flagged(label), label)


class ScreeningTest(unittest.TestCase):
    def about(self, label, kind="choice"):
        found = form_fields.screening(Form("", "", [Field(label, kind, True)]))
        return found[0]["about"] if found else ""

    def test_questions_that_can_reject(self):
        for label, kind, about in (
            ("Will you now or in the future require visa sponsorship?", "yes/no", "work permit"),
            ("Are you legally eligible to work in the country you apply in?", "yes/no", "work permit"),
            ("Where are you currently based?", "text", "location"), ("Which city/country are you located?", "long text", "location"),
            ("Ready to move to Paris?", "yes/no", "office or move"), ("How many years of experience do you have with Go?", "text", "years"),
            ("Are you able to work during our core hours (10 am to 2 pm)?", "yes/no", "time zone"),
            ("What are your salary expectations?", "long text", "pay"), ("How soon can you start?", "choice", "start date"),
            ("Do you have experience with Swift?", "yes/no", "skill"), ("What is your level of English?", "choice", "skill"),
            ("Are you over the age of 18?", "yes/no", "a yes or no"),
        ):
            with self.subTest(label):
                self.assertEqual(self.about(label, kind), about)

    def test_other_questions_are_left_alone(self):
        for label, kind in (("Phone Number (include country code)", "text"), ("Gender", "choice"), ("Full name", "text"),
                            ("How did you hear about us?", "choice"), ("Do you have any relatives working here?", "yes/no"),
                            ("Do you consent to our privacy policy?", "yes/no"), ("Resume", "file"), ("Your country site", "note"),
                            ("Describe your years of experience in Python", "long text")):
            with self.subTest(label):
                self.assertEqual(self.about(label, kind), "")

    def test_answers_to_write(self):
        form = Form("", "", [Field("Why us?", "text", True), Field("Describe your experience with Linux", "long text", True),
                             Field("Cover letter", "long text", True), Field("LinkedIn Profile", "long text", False),
                             Field("Anything else we should know?", "long text", False), Field("Salary expectations", "long text", True),
                             Field("Name", "text", True)])
        self.assertEqual(form_fields.own_words(form), ["Why us?", "Describe your experience with Linux"])

    def test_the_report_names_them(self):
        form = Form("Ashby", "Dev", [Field("Do you need a visa?", "yes/no", True), Field("Why us?", "long text", True)])
        text = form_fields.report(form, form_fields.Ui(io.StringIO()))
        self.assertIn("work permit: Do you need a visa?", text)
        self.assertIn("starting from your own words", text)
        self.assertNotIn("Can be set to reject", form_fields.report(Form("", "", [Field("Name", "text", True)]), form_fields.Ui(io.StringIO())))


class MainTest(unittest.TestCase):
    def run_main(self, args, get_json):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = form_fields.main(args, get_json=get_json)
        return code, out.getvalue(), err.getvalue()

    def test_json_and_text(self):
        url = "https://apply.workable.com/j/0C7FFAEE7C"
        code, out, _ = self.run_main([url, "--format", "json"], lambda link: WORKABLE)
        self.assertEqual((code, json.loads(out)["cover_letter"]), (0, "required"))
        code, out, _ = self.run_main([url], lambda link: WORKABLE)
        self.assertIn("Cover letter: required", out)

    def test_failure_says_to_open_the_form(self):
        def refuse(link):
            raise urllib.error.HTTPError(link, 404, "gone", {}, None)
        for url, get_json in (("https://ats.rippling.com/x", None), ("https://apply.workable.com/j/0C7FFAEE7C", refuse)):
            code, out, err = self.run_main([url], get_json)
            self.assertEqual((code, out), (form_fields.UNREADABLE, ""))
            self.assertIn("Open it in a browser", err)


class WholeFormTest(unittest.TestCase):
    def test_greenhouse_compliance_and_demographic_questions_are_listed(self):
        data = {"title": "Dev", "questions": [
                    {"label": "Why us?", "description": "<p>Please do not use AI to write this.</p>", "required": True,
                     "fields": [{"type": "textarea"}]}],
                "compliance": [{"type": "eeoc", "questions": [
                    {"label": "VeteranStatus", "required": False, "fields": [{"type": "multi_value_single_select"}]}]}],
                "demographic_questions": {"description": "<p>Optional</p>", "questions": [
                    {"label": "Pronouns", "required": False, "type": "multi_value_single_select"}]}}
        form = form_fields.greenhouse("acme", "1", lambda url, body=None: data)
        self.assertEqual([f.label for f in form.fields][:3], ["Why us?", "VeteranStatus", "Pronouns"])
        self.assertEqual(form_fields.notices(form), ["Please do not use AI to write this."])


if __name__ == "__main__":
    unittest.main()
