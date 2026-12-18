# Policy

Reference: `layers/policy/*`, `config/policy/{rules,catalog,decisions}.yaml`, `infra/opa/policies/tools.rego`, `target/sql_classify.py`.

## Model

Grants of role, tool, maximum data class, allowed purposes and an approval flag, over ordered classes. The reference uses `public < internal < personal < financial < identifier`. Change the classes to fit the host, keeping the order.

```yaml
classes: [public, internal, personal, financial, identifier]
grants:
  - {role: viewer, tool: read_sql, max_class: public, purposes: ["*"]}
  - {role: support, tool: send_notification, purposes: [support], approval: true}
```

A catalog labels each table and column with a class. An unknown table or column counts as the most sensitive class, so a new column is closed until someone labels it.

## Reason codes

Return a code with every decision: `policy.no_grant`, `policy.purpose_not_allowed`, `policy.data_class_too_high`, `policy.approval_required`, `policy.unparseable_sql`, `policy.no_decision`, `policy.error`. Audit rows are only useful if they say why.

## One decision table, any engine

`decisions.yaml` lists requests with the expected verdict and exact reasons. Run it against every engine. A new engine is correct when it passes every row. OPA and Casbin both pass in the reference. Casbin returns only allow or deny, so reasons are rebuilt in Python.

## SQL

If the model writes SQL, parse it (sqlglot) and take the most sensitive column it touches. `SELECT *` means all columns. Multiple statements or a parse failure means deny. Non-SELECT is its own tool with the top class. Also run the query in a read-only transaction, so a bug in the classifier cannot write.

Known gap: a query with no table, such as one that reads the current user, counts as `internal` and runs.

## Approval and irreversible actions

Give the model a tool that only queues the action. Approval is a separate route that requires an approver role, and the database refuses the final state without a named approver (a check constraint), so a bug cannot skip it.

## What the host must decide

- The classes and which columns belong to each.
- Which roles exist and where their identity comes from. The reference reads headers, which is not authentication. A real host needs sign in.
- Purposes, and whether they come from consent records.
- Row level rules, which the reference does not have.

For a host with no tools, skip this layer and say so in the plan.
