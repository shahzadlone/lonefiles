import unittest

from leview_multi import render_html, stack_order


def package(slug, base, head):
    return {
        "slug": slug,
        "title": f"PR {slug}",
        "subtitle": "",
        "status": "complete",
        "verdict": "approve",
        "summary": "Clean",
        "validated_issues": 0,
        "comment_count": 0,
        "target_url": f"https://github.com/example/repo/pull/{slug[2:]}",
        "repository": "example/repo",
        "base": base,
        "head": head,
        "base_ref": f"base-{base}",
        "head_ref": f"head-{head}",
    }


class AggregateTests(unittest.TestCase):
    def test_matching_sha_edges_order_a_shuffled_input(self):
        first = package("pr1", "a" * 40, "b" * 40)
        second = package("pr2", "b" * 40, "c" * 40)
        third = package("pr3", "c" * 40, "d" * 40)
        ordered, cycle = stack_order([third, first, second], False)
        self.assertFalse(cycle)
        self.assertEqual([item["slug"] for item in ordered], ["pr1", "pr2", "pr3"])

    def test_unlinked_input_order_is_preserved(self):
        first = package("pr1", "a" * 40, "b" * 40)
        second = package("pr2", "x" * 40, "y" * 40)
        ordered, cycle = stack_order([second, first], False)
        self.assertTrue(cycle)
        self.assertEqual([item["slug"] for item in ordered], ["pr2", "pr1"])

    def test_cycle_is_reported_without_reordering(self):
        first = package("pr1", "b" * 40, "a" * 40)
        second = package("pr2", "a" * 40, "b" * 40)
        ordered, cycle = stack_order([first, second], False)
        self.assertTrue(cycle)
        self.assertEqual([item["slug"] for item in ordered], ["pr1", "pr2"])

    def test_aggregate_has_navigation_and_accessible_filters(self):
        manifest = {
            "title": "Stacked review",
            "description": "Description",
            "repository": "example/repo",
            "packages": [package("pr1", "a" * 40, "b" * 40)],
        }
        html = render_html(manifest)
        self.assertIn('href="pr1/"', html)
        self.assertIn('id="search"', html)
        self.assertIn('id="verdict"', html)
        self.assertIn('id="empty"', html)
        self.assertNotIn("http://fonts.", html)


if __name__ == "__main__":
    unittest.main()
