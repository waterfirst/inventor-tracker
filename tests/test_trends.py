from __future__ import annotations

import datetime
import unittest
from unittest.mock import patch

from backend import importers, openalex, portfolio, report, trends


def record(year: int, index: int, ipc: str, org: str, term: str, team: list[str]) -> dict:
    return {
        "title": f"{term} 핵심 기술 {index}",
        "abstract": f"{term} 성능 향상 구조",
        "applicant": org,
        "inventors": ["홍길동", *team],
        "application_number": f"10{year}{index:04d}",
        "application_date": f"{year}0101",
        "application_date_obj": datetime.date(year, 1, 1),
        "ipc_codes": [ipc],
        "register_status": "공개",
        "url": "https://example.test/patent",
    }


class TrendIntelligenceTest(unittest.TestCase):
    def setUp(self):
        self.records = []
        for year in range(2015, 2019):
            for index in range(2):
                self.records.append(record(year, index, "G02F1/00", "A 디스플레이", "액정 배향", ["김LCD"]))
        for year in range(2019, 2023):
            for index in range(2):
                self.records.append(record(year, index, "H10K59/00", "B 디스플레이", "OLED 발광", ["이OLED"]))

    def test_detects_shift_and_keeps_evidence(self):
        result = trends.build(self.records, "홍길동", recent_years=3)
        self.assertEqual(result["scope"]["records"], 16)
        self.assertTrue(any(2018 <= item["year"] <= 2020 for item in result["change_points"]))
        self.assertTrue(any(item["topic"] == "H10K" for item in result["emerging_topics"]))
        self.assertTrue(all(item["evidence_ids"] for item in result["change_points"]))
        self.assertGreaterEqual(len(result["technology_eras"]), 2)

    def test_network_contains_people_and_organizations(self):
        network = trends.build(self.records, "홍길동")["network"]
        node_ids = {node["id"] for node in network["nodes"]}
        self.assertIn("inv:홍길동", node_ids)
        self.assertIn("org:A 디스플레이", node_ids)
        self.assertIn(["김LCD", 8], network["top_collaborators"])

    def test_self_contained_report_contains_intelligence(self):
        intelligence = trends.build(self.records, "홍길동")
        data = {
            "profile": "홍길동",
            "confirmed": self.records,
            "review": [],
            "rejected": [],
            "total_found": len(self.records),
            "summary_all": {"applicants": [], "ipc": [], "years": []},
            "summary_confirmed": {"applicants": [], "ipc": [], "years": []},
            "colleagues": [],
            "threshold": 5,
            "scholar": {},
            "warnings": [],
            "intelligence": intelligence,
        }
        html = report.build(data, {"ipc_profile": [], "ipc_exclude": [], "affiliation_history": []})
        self.assertIn("기술개발 인텔리전스", html)
        self.assertIn("근거 ID", html)
        self.assertNotIn("<script", html)

    def test_external_schema_normalization(self):
        rows = [{
            "Invention Title": "Flexible OLED",
            "Assignee": "Example Display",
            "Inventor": "A Kim; B Lee",
            "Filing Date": "2024-03-02",
            "CPC": "H10K59/00; G09G3/00",
            "Publication No": "US-1",
        }]
        item = importers.normalize_records(rows, "epo-export")[0]
        self.assertEqual(item["application_date"], "20240302")
        self.assertEqual(item["inventors"], ["A Kim", "B Lee"])
        self.assertEqual(item["ipc_codes"][0], "H10K59/00")

    @patch("backend.openalex._get")
    def test_openalex_ranks_exact_name_before_popular_near_match(self, mocked_get):
        mocked_get.return_value = {"results": [
            {"id": "https://openalex.org/A1", "display_name": "Nak Cho Choi", "works_count": 1,
             "cited_by_count": 9, "last_known_institutions": [{"display_name": "Korea University"}]},
            {"id": "https://openalex.org/A2", "display_name": "Nak-Jun Choi", "works_count": 200,
             "cited_by_count": 999, "last_known_institutions": [{"display_name": "Other"}]},
        ]}
        rows = openalex.search_authors("Nak Cho Choi", "Samsung Display", 2)
        self.assertEqual(rows[0]["openalex_id"], "A1")

    def test_multi_target_portfolio_comparison(self):
        def result(name, ipc, collaborator):
            return {
                "profile": name, "confirmed": [{}], "review": [], "colleagues": [[collaborator, 2]],
                "summary_confirmed": {"ipc": [[ipc, 1]], "applicants": [["공통회사", 1]], "years": [["2024", 1]]},
                "intelligence": {"change_points": [], "emerging_topics": [], "data_quality": {"overall": 90}},
            }
        compared = portfolio.compare([result("A", "H10K", "공동연구자"), result("B", "H10K", "공동연구자")])
        self.assertEqual(compared["shared_technologies"][0]["item"], "H10K")
        self.assertEqual(compared["shared_collaborators"][0]["target_count"], 2)


if __name__ == "__main__":
    unittest.main()
