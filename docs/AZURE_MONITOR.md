# Optional Azure Monitor / Application Insights integration

This path is implemented as optional local application configuration; cloud credentials/resources are required and it has not been deployed or verified against a live Azure resource.

1. Create an Application Insights resource in your own Azure subscription. Azure telemetry and resources may incur usage charges.
2. Install the optional dependency set: `python -m pip install -r requirements-azure.txt`.
3. Set the Application Insights connection string as an environment variable in your own terminal; never write it into source control.
4. Ensure `OTEL_EXPORTER_OTLP_ENDPOINT` is unset so the Azure backend is selected rather than the Jaeger backend.
5. Launch the lab normally. Each service sets its distinct OpenTelemetry service.name. Generate traffic and inspect Application Insights.

Windows PowerShell:

```powershell
$env:APPLICATIONINSIGHTS_CONNECTION_STRING = "YOUR_RESOURCE_CONNECTION_STRING"
Remove-Item Env:OTEL_EXPORTER_OTLP_ENDPOINT -ErrorAction SilentlyContinue
python scripts/start.py
```

Clear the variable after the demo: `Remove-Item Env:APPLICATIONINSIGHTS_CONNECTION_STRING`.

Use `deploy/azure/investigation.kql` in the connected Log Analytics workspace. Run each example separately. AppRequests tracks application requests; AppDependencies contains dependency calls; OperationId can correlate distributed telemetry. The local application's trace ID is a separate field; do not assume it equals Azure OperationId.

The Azure Monitor distro uses the OpenTelemetry resource and environment variable contract; the project disables automatic FastAPI instrumentation and explicitly attaches instrumentation to the app, then instruments HTTPX to propagate distributed tracing. OTLP to Jaeger is a separate optional backend. Only use synthetic workload data; monitor ingestion cost and configure sampling/retention appropriately. Local analytics use the project's own bounded call-event store and do not require cloud connectivity.

Official references:
- https://learn.microsoft.com/en-us/python/api/overview/azure/monitor-opentelemetry-readme
- https://learn.microsoft.com/en-us/azure/azure-monitor/reference/tables/apprequests
- https://learn.microsoft.com/en-us/azure/azure-monitor/reference/tables/appdependencies

The existing optional Azure VM Bicep template is not a deployed service. The Azure Pipelines YAML is configured but has not executed in Azure DevOps.
