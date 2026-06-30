package medviet.data_access

import future.keywords.if
import future.keywords.in

# Default: deny all
default allow := false

# Admin gets full access
allow if {
    input.user.role == "admin"
}

# ML Engineer can read/write training data and model artifacts
allow if {
    input.user.role == "ml_engineer"
    input.resource in {"training_data", "model_artifacts"}
    input.action in {"read", "write"}
}

# ML Engineer CANNOT delete production data
deny if {
    input.user.role == "ml_engineer"
    input.resource == "production_data"
    input.action == "delete"
}

# Data Analyst can only read aggregated metrics and write reports
allow if {
    input.user.role == "data_analyst"
    input.resource in {"aggregated_metrics", "reports"}
    input.action in {"read", "write"}
}

# Intern can only access sandbox data
allow if {
    input.user.role == "intern"
    input.resource == "sandbox_data"
    input.action in {"read", "write"}
}

# Rule: nobody can export restricted data outside VN servers
deny if {
    input.data_classification == "restricted"
    input.destination_country != "VN"
}
