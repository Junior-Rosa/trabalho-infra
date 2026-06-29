output "api_url" {
  value = "http://localhost:${var.api_node_port}"
}

output "dashboard_url" {
  value = "http://localhost:${var.dashboard_node_port}"
}

output "grafana_url" {
  value       = var.enable_monitoring ? "http://localhost:${var.grafana_node_port}" : "monitoramento desabilitado"
  description = "Usuário admin / senha admin (alterar em produção)"
}
