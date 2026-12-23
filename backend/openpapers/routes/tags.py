"""Tags and the rules that set them."""

from __future__ import annotations

from ._stub import stub_router

router = stub_router(
    "tags",
    (
        ("GET", "/tags", "list_tags"),
        ("POST", "/tags", "add_tag"),
        ("PATCH", "/tags/{tag_id}", "change_tag"),
        ("DELETE", "/tags/{tag_id}", "delete_tag"),
        ("GET", "/tag-rules", "list_tag_rules"),
        ("POST", "/tag-rules", "add_tag_rule"),
        ("PATCH", "/tag-rules/{rule_id}", "change_tag_rule"),
        ("DELETE", "/tag-rules/{rule_id}", "delete_tag_rule"),
    ),
)
