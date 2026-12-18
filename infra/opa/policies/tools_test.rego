# Run with: make policy-test
package guardrail.tools_test

import rego.v1

import data.guardrail.tools

rules := {
	"classes": ["public", "internal", "personal", "financial", "identifier"],
	"grants": [
		{"role": "support", "tool": "read_sql", "max_class": "personal", "purposes": ["support"]},
		{"role": "support", "tool": "send_notification", "purposes": ["support"], "approval": true},
	],
}

test_allows_within_class_and_purpose if {
	d := tools.decision with data.guardrail.rules as rules
		with input as {"role": "support", "tool": "read_sql", "purpose": "support", "data_class": "personal"}
	d.allow
}

test_denies_class_above_max if {
	d := tools.decision with data.guardrail.rules as rules
		with input as {"role": "support", "tool": "read_sql", "purpose": "support", "data_class": "identifier"}
	not d.allow
	d.reasons == ["policy.data_class_too_high"]
}

test_denies_wrong_purpose if {
	d := tools.decision with data.guardrail.rules as rules
		with input as {"role": "support", "tool": "read_sql", "purpose": "marketing", "data_class": "personal"}
	d.reasons == ["policy.purpose_not_allowed"]
}

test_denies_missing_grant if {
	d := tools.decision with data.guardrail.rules as rules
		with input as {"role": "intern", "tool": "read_sql", "purpose": "support"}
	d.reasons == ["policy.no_grant"]
}

test_unknown_class_is_treated_as_most_sensitive if {
	d := tools.decision with data.guardrail.rules as rules
		with input as {"role": "support", "tool": "read_sql", "purpose": "support", "data_class": "mystery"}
	not d.allow
}

test_approval_flag_is_returned if {
	d := tools.decision with data.guardrail.rules as rules
		with input as {"role": "support", "tool": "send_notification", "purpose": "support"}
	d.allow
	d.approval
}
