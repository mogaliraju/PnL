-- Add level L0, ordered before every existing level, at 7 USD/h. Additive: new rows only,
-- no existing row changes.
INSERT INTO level (code, name, sort_order)
SELECT 'L0', 'L0', COALESCE(MIN(sort_order), 0) - 1 FROM level
WHERE NOT EXISTS (SELECT 1 FROM level WHERE code = 'L0');

-- L0 = 7 USD/h on the published card and the open draft, for every category that offers at
-- least one level on that card (a category with no rates, such as one not priced yet, stays
-- empty). Saved projects keep the rate card stored in their payload, so no figure changes.
INSERT INTO rate_card_rate (rate_card_id, category_id, level_id, rate_usd)
SELECT DISTINCT r.rate_card_id, r.category_id, l0.id, 7
FROM rate_card_rate r
JOIN rate_card c ON c.id = r.rate_card_id AND c.status IN ('published', 'draft')
CROSS JOIN (SELECT id FROM level WHERE code = 'L0') l0
WHERE r.rate_usd IS NOT NULL
ON CONFLICT (rate_card_id, category_id, level_id) DO NOTHING;
