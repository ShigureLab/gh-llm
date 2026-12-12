# Merge a PR or native stack

Inspect the current head, review decision, check requirements and destination.

```bash
gh-llm pr view "$pr" --repo "$repo" --show meta,stack,checks,mergeability
```

An unknown status cannot establish readiness. Check required jobs separately from optional failures. For native stacks, verify the target branch and the complete merge scope. It includes the selected PR and open layers below it. The operator must authorize the entire scope. Higher layers stay outside the request.

For an authorized merge, use the inspected head and a permitted method. The example uses squash. `--show mergeability,actions` displays method-specific commands when no blockers are reported.

```bash
gh-llm pr merge "$pr" --repo "$repo" --squash --head "$head"
```

The default honors the target branch queue. A pending request can return exit 2 with a UUID. Resume that request with its original options.

```bash
gh-llm pr merge-status "$uuid" --pr "$pr" --repo "$repo" --timeout 60
```

An existing request retains its original options. After uncertain network results, inspect the PR or request before any retry. Treat `enqueued` as pending and verify the eventual PR state before reporting a merge.
