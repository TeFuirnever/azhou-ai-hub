from dataclasses import replace
import unittest

from scripts import engineering_kit_catalog as catalog


def entry(name, *, hard=(), optional=()):
    return catalog.Entry(catalog.SkillId("fixture", "", name),
                         tuple(catalog.SkillId("fixture", "", x) for x in hard),
                         tuple(catalog.SkillId("fixture", "", x) for x in optional))


def projection(item, *, name=None, gate=catalog.Gate.PACKAGED):
    return catalog.Projection(item.id, name or item.id.name, gate)


class CatalogTest(unittest.TestCase):
    def test_topology_is_deterministic_and_prerequisites_precede_dependents(self):
        a, b, c = entry("a", hard=("c",)), entry("b"), entry("c", hard=("b",))
        items = (a, b, c)
        choices = tuple(map(projection, items))
        first = catalog.resolve(items, choices)
        second = catalog.resolve(tuple(reversed(items)), tuple(reversed(choices)))
        self.assertEqual(first, second)
        self.assertEqual(tuple(row.entry.id.name for row in first), ("b", "c", "a"))

    def test_duplicates_unknown_dependencies_and_projection_ids_fail_closed(self):
        a, b = entry("a"), entry("b", hard=("missing",))
        with self.assertRaisesRegex(catalog.CatalogError, "duplicate.*fixture/a"):
            catalog.resolve((a, a), (projection(a),))
        with self.assertRaisesRegex(catalog.CatalogError, "unknown dependency.*fixture/missing"):
            catalog.resolve((a, b), (projection(a), projection(b)))
        optional = entry("a", optional=("missing",))
        with self.assertRaisesRegex(catalog.CatalogError, "unknown dependency.*fixture/missing"):
            catalog.resolve((optional,), (projection(optional),))
        with self.assertRaisesRegex(catalog.CatalogError, "unknown projection.*fixture/b"):
            catalog.resolve((a,), (projection(b),))
        with self.assertRaisesRegex(catalog.CatalogError, "duplicate projection.*fixture/a"):
            catalog.resolve((a,), (projection(a), projection(a)))

    def test_cycle_reports_an_actual_path_not_merely_affected_dependents(self):
        a = entry("a", hard=("b",))
        b = entry("b", hard=("a",))
        c = entry("c", hard=("b",))
        with self.assertRaisesRegex(catalog.CatalogError,
                                    "fixture/a -> fixture/b -> fixture/a"):
            catalog.resolve((c, b, a), tuple(map(projection, (a, b, c))))

    def test_output_name_collisions_use_casefold(self):
        a, b = entry("a"), entry("b")
        with self.assertRaisesRegex(catalog.CatalogError, "collision.*Review.*review"):
            catalog.resolve((a, b), (projection(a, name="Review"), projection(b, name="review")))
        for name in ("../x", "a/b", "a\\b", ""):
            with self.subTest(name=name), self.assertRaisesRegex(catalog.CatalogError, "native name"):
                catalog.resolve((a,), (catalog.Projection(a.id, name),))

    def test_projection_gate_requires_the_typed_enum(self):
        a = entry("a")
        with self.assertRaisesRegex(catalog.CatalogError, "invalid declared gate"):
            catalog.resolve((a,), (catalog.Projection(a.id, "a", "packaged"),))

    def test_transitive_block_and_optional_dependency_remain_distinct(self):
        a, b = entry("a"), entry("b", hard=("a",))
        c = entry("c", hard=("b",))
        d = entry("d", optional=("a",))
        rows = catalog.resolve((d, c, a, b),
                               (projection(a, gate=catalog.Gate.DISPATCH_REQUIRED),
                                projection(b), projection(c), projection(d)))
        by_name = {row.entry.id.name: row for row in rows}
        self.assertEqual(by_name["a"].gate, catalog.Gate.DISPATCH_REQUIRED)
        self.assertEqual(by_name["b"].gate, catalog.Gate.DEPENDENCY_REQUIRED)
        self.assertEqual(by_name["b"].blocked_by, (a.id,))
        self.assertEqual(by_name["c"].blocked_by, (b.id,))
        self.assertEqual(by_name["d"].gate, catalog.Gate.PACKAGED)
        self.assertEqual(by_name["d"].missing_optional, (a.id,))

    def test_missing_projection_does_not_implicitly_activate_a_dependency(self):
        a = entry("a")
        b = entry("b", hard=("a",))
        rows = {row.entry.id: row for row in catalog.resolve((a, b), (projection(b),))}
        self.assertEqual(rows[a.id].gate, catalog.Gate.NOT_PROJECTED)
        self.assertEqual(rows[b.id].gate, catalog.Gate.DEPENDENCY_REQUIRED)
        self.assertEqual(rows[b.id].blocked_by, (a.id,))

    def test_source_identity_distinct_from_native_alias_and_scanner_projection(self):
        first = catalog.Entry(catalog.SkillId("pstack", "", "thermos"))
        second = catalog.Entry(catalog.SkillId("cursor-toolkit", "thermos", "thermos"))
        full = catalog.Entry(catalog.SkillId("agent-compatibility", "", "check-agent-compatibility"))
        scanner = catalog.Entry(catalog.SkillId("agent-compatibility", "", "scan-agent-compatibility"),
                                derived_from=full.id)
        dependent = entry("a")
        dependent = replace(dependent, hard_dependencies=(full.id,))
        rows = catalog.resolve((first, second, full, scanner, dependent),
                               (projection(first), projection(second, name="cursor-toolkit-thermos"),
                                projection(scanner), projection(dependent)))
        by_id = {row.entry.id: row for row in rows}
        self.assertEqual(by_id[first.id].projection.native_name, "thermos")
        self.assertEqual(by_id[second.id].projection.native_name, "cursor-toolkit-thermos")
        self.assertEqual(by_id[scanner.id].gate, catalog.Gate.PACKAGED)
        self.assertEqual(by_id[full.id].gate, catalog.Gate.NOT_PROJECTED)
        self.assertEqual(by_id[dependent.id].gate, catalog.Gate.DEPENDENCY_REQUIRED)


if __name__ == "__main__":
    unittest.main()
