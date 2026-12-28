import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "skills" / "job-outreach"
sys.path.insert(0, str(SKILL / "scripts"))
import roles

TITLES = {
    "engineering": ["Senior Engineer, Billing Team", "Software Engineer, Sales Platform", "Growth Engineer",
                    "Software Engineer Growth", "Full-Stack Developer", "Senior Manager, Software Engineering"],
    "QA": ["QA Automation Engineer", "Software Engineer in Test"],
    "technical support": ["SysOps Engineer", "Customer Support Engineer", "Technical Support Agent"],
    "customer service": ["Customer Service Representative", "Customer Success Manager"],
    "sales": ["Business Development Representative", "Pessoa Executiva de Vendas", "Sales Engineer",
              "Solutions Engineer (Pre-Sales)", "Account Executive - Marketing Cloud", "Manager, Sales"],
    "marketing": ["Product Marketing Manager", "Developer Marketing Manager", "SEO Lead"],
    "data": ["Marketing Data Analyst", "Data Scientist"],
    "HR and recruiting": ["Engineering Recruiter", "People Operations Partner"],
    "product": ["Senior Product Manager"],
    "design": ["Product Designer"],
    "finance": ["Senior Accountant"],
    "legal": ["Commercial Counsel"],
    "operations": ["Operations Manager"],
    None: ["Wizard of Light", "Program Lead", "Chief of Staff", ""],
}

PROFILE = """# Profile
## Experience
| Dates | Company | Role | One line |
|---|---|---|---|
| 2024 | Acme | Backend Developer | Sales dashboards |

## Targets
- fintech and payments
- also open to: contract, technical support
- Titles to skip: sales

Hard filters:
- Pay models I accept: no commission-only sales
"""

CV = """# Ada Example

**Data Analyst | Dashboards**

## Experience

### QA Tester · Globex | 2022 - 2023
- Worked with the marketing team.

## Education

### Diploma in Accounting · Some School | 2020
"""


class RolesTest(unittest.TestCase):
    def test_family_of_a_title(self):
        for kind, titles in TITLES.items():
            for title in titles:
                self.assertEqual(roles.family(title), kind, title)

    def test_data_people_also_fit_data_engineering(self):
        self.assertTrue(roles.fits("Machine Learning Engineer", {"data"}))
        self.assertFalse(roles.fits("Backend Engineer", {"data"}))

    def test_families_come_from_profile_cv_and_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(roles.candidate_families(folder), set())
            (folder / "profile.md").write_text(PROFILE, encoding="utf-8")
            self.assertEqual(roles.candidate_families(folder), {"engineering", "technical support"})
            (folder / "cv.md").write_text(CV, encoding="utf-8")
            (folder / "targets.csv").write_text("Company,Role,Status\nInitech,Product Designer,Sent\n",
                                                encoding="utf-8")
            self.assertEqual(roles.candidate_families(folder),
                             {"engineering", "technical support", "data", "QA", "design"})


if __name__ == "__main__":
    unittest.main()
