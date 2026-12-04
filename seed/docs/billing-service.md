# billing-service

## Overview
billing-service is owned by the **Payments team** and written in Java. It listens on port **8081**.
The service was first deployed three years ago and has been extended many times since. Most of the code is covered by unit tests, although the integration tests are slower and flakier than the team would like. Deployments go through the shared CI pipeline, which runs linting, tests and a canary release before a full rollout. Dashboards for traffic, error rate and saturation live in the team's monitoring folder, and alerts page the on-call engineer. The runbook covers restarts, scaling up, rolling back a release and rotating credentials. Capacity planning happens once a quarter, based on the previous quarter's peak traffic plus a safety margin. The team holds a short weekly review of open bugs and a monthly review of operational metrics. Documentation is kept next to the code and reviewed with every significant change.

## Performance
Over the last quarter the p95 latency was **310 ms**. Latency is measured at the load balancer,
so it includes network time as well as the time spent inside the service itself.
Traffic is highest on weekday mornings and lowest on Sunday nights.

## Reliability
The service had **7 incidents** last quarter. Each incident has a written post-mortem with a
timeline, the root cause, and follow-up actions with owners and due dates.

## Top risk
Invoice generation runs as one nightly batch; if it fails, nobody is billed until someone reruns it manually.

## Notes
The service was first deployed three years ago and has been extended many times since. Most of the code is covered by unit tests, although the integration tests are slower and flakier than the team would like. Deployments go through the shared CI pipeline, which runs linting, tests and a canary release before a full rollout. Dashboards for traffic, error rate and saturation live in the team's monitoring folder, and alerts page the on-call engineer. The runbook covers restarts, scaling up, rolling back a release and rotating credentials. Capacity planning happens once a quarter, based on the previous quarter's peak traffic plus a safety margin. The team holds a short weekly review of open bugs and a monthly review of operational metrics. Documentation is kept next to the code and reviewed with every significant change.
