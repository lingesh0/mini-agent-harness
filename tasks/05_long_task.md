The `docs/` folder in the workspace has one markdown file per service.

1. List the files in `docs/`, then read each file one at a time.
2. Write `services_report.md` with:
   - a markdown table: Service | Owner | Language | Port | p95 latency (ms) | Incidents
   - a "Top risks" section with one bullet per service
   - a final line `Total incidents: N` with the sum of all incidents
3. Read `services_report.md` back and check every service, port and number against what
   you read. Fix the report if anything is wrong.
