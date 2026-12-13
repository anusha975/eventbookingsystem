export type ServiceStatus = "ok" | "degraded";
export type DatabaseStatus = "connected" | "disconnected" | "not_configured";

export interface HealthResponse {
  status: ServiceStatus;
  service: string;
  environment: string;
  version: string;
  database: DatabaseStatus;
}
