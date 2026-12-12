"""Read a complete forward GitHub connection without silently dropping nodes."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

type Node = dict[str, object]


def collect_nodes(fetch: Callable[[str | None], Node], *, name: str) -> list[Node]:
    """Fail before returning any results if the connection moved or was incomplete."""
    after = None
    total = None
    nodes: list[Node] = []
    ids: set[str] = set()
    cursors: set[str] = set()
    while True:
        page = fetch(after)
        count = page.get("totalCount")
        info = page.get("pageInfo")
        rows = page.get("nodes")
        if type(count) is not int or count < 0 or not isinstance(rows, list):
            raise RuntimeError(f"incomplete {name} connection")
        if not isinstance(info, dict) or not isinstance(info.get("hasNextPage"), bool):
            raise RuntimeError(f"missing {name} pageInfo")
        if total is not None and total != count:
            raise RuntimeError(f"{name} count changed during pagination, retry the read")
        total = count
        for row in rows:
            node_id = row.get("id") if isinstance(row, dict) else None
            if not isinstance(node_id, str) or not node_id or node_id in ids:
                raise RuntimeError(f"missing or duplicate {name} ID, retry the read")
            ids.add(node_id)
            nodes.append(row)
        if not info["hasNextPage"]:
            if len(nodes) != total:
                raise RuntimeError(f"incomplete {name} connection, read {len(nodes)} of {total}")
            return nodes
        cursor = info.get("endCursor")
        if not rows or len(nodes) >= total or not isinstance(cursor, str) or not cursor or cursor in cursors:
            raise RuntimeError(f"{name} pagination did not advance")
        cursors.add(cursor)
        after = cursor
