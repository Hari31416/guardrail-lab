# Tool access policy. The grants and class order come from data.guardrail.rules,
# which the backend loads from config/policy/rules.yaml. No rule is written here
# per role, so changing who may do what never needs a Rego edit.
package guardrail.tools

import rego.v1

classes := data.guardrail.rules.classes

# Unknown classes rank above every known one, so they are never allowed by accident.
rank(c) := i if {
	some i, x in classes
	x == c
}

rank(c) := count(classes) if not c in classes

requested_rank := rank(object.get(input, "data_class", "public"))

matching := [g |
	some g in data.guardrail.rules.grants
	g.role == input.role
	g.tool == input.tool
]

purpose_ok(g) if "*" in g.purposes

purpose_ok(g) if input.purpose in g.purposes

class_ok(g) if not g.max_class

class_ok(g) if requested_rank <= rank(g.max_class)

allowed := [g |
	some g in matching
	purpose_ok(g)
	class_ok(g)
]

deny_reason := "policy.no_grant" if count(matching) == 0

deny_reason := "policy.purpose_not_allowed" if {
	count(matching) > 0
	count([g | some g in matching; purpose_ok(g)]) == 0
}

deny_reason := "policy.data_class_too_high" if {
	count([g | some g in matching; purpose_ok(g)]) > 0
	count(allowed) == 0
}

decision := {"allow": true, "reasons": [], "approval": count([g | some g in allowed; g.approval]) > 0} if count(allowed) > 0

decision := {"allow": false, "reasons": [deny_reason], "approval": false} if count(allowed) == 0
