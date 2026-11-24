from __future__ import annotations

import unittest

from career.services.cv_content import (
    _ENGLISH_ATS_CLAUSES,
    _ENGLISH_ATS_EXPERIENCE_SCOPE,
    _PORTUGUESE_ATS_CLAUSES,
    _PORTUGUESE_ATS_EXPERIENCE_SCOPE,
    _apply_defensible_portuguese_ats_keywords,
    _apply_defensible_english_ats_keywords,
    _build_ats_coverage,
    _english_ats_key,
    _portuguese_ats_key,
)


class PortugueseAtsClauseTests(unittest.TestCase):
    def test_cv038_canonical_keywords_resolve_to_curated_pt_br_clauses(self) -> None:
        expected = {
            "Scenario Analysis": "analise de cenarios",
            "Operational Planning": "planejamento operacional",
            "Process Improvement": "melhoria de processos",
            "Team Leadership": "lideranca de equipes",
        }
        for keyword, key in expected.items():
            with self.subTest(keyword=keyword):
                self.assertEqual(_portuguese_ats_key(keyword), key)
                self.assertIn(key, _PORTUGUESE_ATS_CLAUSES)
                self.assertIn(key, _PORTUGUESE_ATS_EXPERIENCE_SCOPE)

    def test_cv042_english_registry_keywords_have_clause_and_scope(self) -> None:
        expected = {
            "Strategic Planning",
            "Process Governance",
            "Executive Reporting",
            "Scenario Analysis",
            "Business Planning",
            "Financial Planning & Analysis (FP&A)",
            "Budget Management",
            "Market Intelligence",
            "Process Optimization",
            "Decision Automation",
            "Automation with AI",
            "SaaS Operations",
        }
        for keyword in expected:
            with self.subTest(keyword=keyword):
                key = _english_ats_key(keyword)
                self.assertIn(key, _ENGLISH_ATS_CLAUSES)
                self.assertIn(key, _ENGLISH_ATS_EXPERIENCE_SCOPE)

    def test_registry_pt_br_materialization_is_idempotent(self) -> None:
        cases = [
            ("Data-Driven Strategy", "ifood_diretor_operacoes", "abordagem data-driven", "similar"),
            ("Executive Presentations", "vivareal_planejamento_operacoes", "apresentações executivas", "similar"),
            ("Storytelling", "ifood_diretor_operacoes", "storytelling", "exact"),
            ("Team Development", "vivareal_planejamento_operacoes", "desenvolvimento de equipes", "similar"),
            ("Operational Governance", "ifood_diretor_operacoes", "governança operacional", "similar"),
        ]
        for keyword_text, experience_id, variant, expected_mode in cases:
            with self.subTest(keyword=keyword_text):
                keyword = {
                    "keyword": keyword_text,
                    "experiencia_alvo": experience_id,
                    "prioridade": 1,
                    "bullet_sugerido": "utilizando",
                }
                experience = {
                    "id": experience_id,
                    "company": "iFood" if experience_id.startswith("ifood") else "VivaReal",
                    "role": "Operations",
                    "bullets": [
                        "Resumo factual.",
                        f"Ritos de operação e {variant}.",
                        "Resultado de 20%",
                    ],
                }
                once = _apply_defensible_portuguese_ats_keywords(experience, [keyword])
                twice = _apply_defensible_portuguese_ats_keywords(once, [keyword])
                self.assertEqual(once["bullets"], twice["bullets"])
                self.assertIn(variant, " ".join(twice["bullets"]).casefold())
                coverage = _build_ats_coverage([twice], [keyword])
                self.assertEqual(coverage[0]["coverage_mode"], expected_mode)

    def test_lafinteca_top_keywords_have_defensible_canonical_clauses(self) -> None:
        expected = {
            "governanca operacional",
            "lideranca interfuncional",
            "automacao de processos",
            "escalabilidade operacional",
            "otimizacao de processos",
        }
        self.assertTrue(expected.issubset(_PORTUGUESE_ATS_CLAUSES))
        for keyword in expected:
            self.assertNotIn("R$", _PORTUGUESE_ATS_CLAUSES[keyword])

    def test_daki_top_keywords_have_defensible_canonical_clauses(self) -> None:
        expected = {
            "logistica de ultima milha",
            "last mile",
            "gestao de p&l",
            "otif",
            "tms",
            "gestao de multiplas unidades",
            "desenvolvimento de liderancas",
            "excelencia operacional",
        }
        self.assertTrue(expected.issubset(_PORTUGUESE_ATS_CLAUSES))
        for keyword in expected:
            self.assertNotIn("R$", _PORTUGUESE_ATS_CLAUSES[keyword])

    def test_canonical_people_management_uses_pt_br_scope_for_coverage(self) -> None:
        selected = [
            {
                "id": "unrelated_story",
                "company": "Acme",
                "role": "Operations Lead",
                "bullets": ["Led a different operating model."],
            },
            {
                "id": "vivareal_planejamento_operacoes",
                "company": "VivaReal",
                "role": "Planning Lead",
                "bullets": ["Estruturei gestão de pessoas e ritos de desenvolvimento."],
            },
        ]

        coverage = _build_ats_coverage(
            selected,
            [
                {
                    "keyword": "People Management",
                    "experiencia_alvo": "Story not selected",
                    "prioridade": 1,
                }
            ],
        )

        self.assertEqual(coverage[0]["experience_id"], "vivareal_planejamento_operacoes")
        self.assertEqual(coverage[0]["coverage_mode"], "similar")

    def test_canonical_people_management_does_not_duplicate_pt_br_clause(self) -> None:
        experience = {
            "id": "vivareal_planejamento_operacoes",
            "company": "VivaReal",
            "role": "Planning Lead",
            "bullets": [
                "Led planning routines.",
                "Estruturei processos e ritos de desenvolvimento.",
                "Improved operating cadence by 20%.",
            ],
        }
        keyword = {
            "keyword": "People Management",
            "experiencia_alvo": "Story not selected",
            "prioridade": 1,
        }

        updated = _apply_defensible_portuguese_ats_keywords(experience, [keyword])
        updated_again = _apply_defensible_portuguese_ats_keywords(updated, [keyword])

        clause = "Liderei a gestão de pessoas da área"
        self.assertEqual(updated_again["bullets"][1].count(clause), 1)

    def test_canonical_customer_experience_cx_resolves_english_clause(self) -> None:
        experience = {
            "id": "wehandle_head_operacoes",
            "company": "WeHandle",
            "role": "Head of Operations",
            "bullets": [
                "Led Customer Experience operations across support and back office.",
                "Built operating routines.",
                "Improved service outcomes by 20%.",
            ],
        }
        keyword = {
            "keyword": "Customer Experience (CX)",
            "experiencia_alvo": "WeHandle — Head of Operations",
            "prioridade": 1,
        }

        self.assertEqual(_english_ats_key(keyword["keyword"]), "customer experience")
        updated = _apply_defensible_english_ats_keywords(experience, [keyword])
        updated_again = _apply_defensible_english_ats_keywords(updated, [keyword])
        coverage = _build_ats_coverage([updated_again], [keyword])

        self.assertEqual(
            updated_again["bullets"][0].count("Customer Experience"), 1
        )
        self.assertEqual(coverage[0]["coverage_mode"], "similar")

    def test_canonical_ecommerce_marketplace_has_defensible_pt_br_clause(self) -> None:
        keyword = {
            "keyword": "E-commerce / Marketplace",
            "experiencia_alvo": "iFood — Diretor de Operações",
            "prioridade": 1,
        }
        experience = {
            "id": "ifood_head_operacoes",
            "company": "iFood",
            "role": "Head de Operações",
            "bullets": [
                "Fui responsável por liveOps e pricing.",
                "Conduzi testes controlados de pricing.",
                "Gerei saving de R$70MM/ano.",
            ],
        }

        self.assertIn("e-commerce", _PORTUGUESE_ATS_CLAUSES)
        self.assertNotIn("R$", _PORTUGUESE_ATS_CLAUSES["e-commerce"])
        updated = _apply_defensible_portuguese_ats_keywords(experience, [keyword])
        updated_again = _apply_defensible_portuguese_ats_keywords(updated, [keyword])

        self.assertEqual(updated_again["bullets"][1].count("e-commerce"), 1)
        coverage = _build_ats_coverage([updated_again], [keyword])
        self.assertEqual(coverage[0]["coverage_mode"], "similar")

    def test_coverage_selects_experience_with_english_variant(self) -> None:
        selected = [
            {
                "id": "first_story",
                "company": "WeHandle",
                "role": "Head of Operations",
                "bullets": ["Led support operations."],
            },
            {
                "id": "second_story",
                "company": "WeHandle",
                "role": "Head of Operations",
                "bullets": ["Led Customer Experience operations."],
            },
        ]
        keyword = {
            "keyword": "Customer Experience (CX)",
            "experiencia_alvo": "WeHandle — Head of Operations",
            "prioridade": 1,
        }

        coverage = _build_ats_coverage(selected, [keyword])

        self.assertEqual(coverage[0]["experience_id"], "second_story")
        self.assertEqual(coverage[0]["coverage_mode"], "similar")

    def test_english_scope_is_used_for_canonical_keyword_coverage(self) -> None:
        selected = [
            {
                "id": "unrelated_story",
                "company": "Acme",
                "role": "Operations Lead",
                "bullets": ["Led a different operating model."],
            },
            {
                "id": "ifood_diretor_operacoes",
                "company": "iFood",
                "role": "Operations Director",
                "bullets": ["Applied Cross-functional Collaboration across teams."],
            },
        ]

        coverage = _build_ats_coverage(
            selected,
            [
                {
                    "keyword": "Cross-Functional Collaboration",
                    "experiencia_alvo": "Story not selected",
                    "prioridade": 1,
                }
            ],
        )

        self.assertEqual(coverage[0]["experience_id"], "ifood_diretor_operacoes")
        self.assertEqual(coverage[0]["coverage_mode"], "exact")

    def test_priority_clause_and_scope_keys_have_no_lost_entries(self) -> None:
        priority_english = {
            "customer experience",
            "large-scale operations",
            "logistics operations",
            "operational planning",
            "operations planning",
            "resource optimization",
            "project management",
            "process automation",
            "team leadership",
            "cost reduction",
            "data analytics & sql",
            "ai-driven support",
            "customer support strategy",
            "technical escalation management",
            "regulated industry compliance",
            "performance management",
            "sla management",
        }

        self.assertEqual(
            priority_english - set(_ENGLISH_ATS_CLAUSES),
            set(),
            "LOST: priority English clause keys",
        )
        self.assertEqual(
            set(_ENGLISH_ATS_EXPERIENCE_SCOPE) - set(_ENGLISH_ATS_CLAUSES),
            set(),
            "LOST: English scope keys",
        )
        self.assertEqual(
            set(_PORTUGUESE_ATS_EXPERIENCE_SCOPE) - set(_PORTUGUESE_ATS_CLAUSES),
            set(),
            "LOST: Portuguese scope keys",
        )


if __name__ == "__main__":
    unittest.main()
