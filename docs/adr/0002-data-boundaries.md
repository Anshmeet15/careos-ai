# ADR 0002 — Organization and facility data boundaries

Status · Accepted for Phase 1

Treat the organization as the tenant boundary and the facility as the
operational access boundary within that tenant. Model departments under their
facility. Staff role assignments establish what users can do and at which
facilities. Organization-wide access, where required, needs an explicit grant.

Resolve organization and facility scope on the server from authenticated
memberships and verified record relationships. Apply scope and action
permissions to reads and writes, including lists, individual records, exports,
and background jobs as those paths are added. Validate that linked records
belong to the permitted scope. Deny operations without a matching grant.

Phase 3 tests must cover allowed access and denial across facilities and
organizations. Pilot rules for cross-facility patient lookup, duplicate
detection, and staff access are Pending.
