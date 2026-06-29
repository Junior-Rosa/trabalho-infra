variable "cluster_name" {
  description = "Nome do cluster k3d"
  type        = string
  default     = "leaderboard"
}

variable "namespace" {
  description = "Namespace Kubernetes onde a aplicação roda"
  type        = string
  default     = "leaderboard"
}

variable "api_node_port" {
  description = "NodePort exposto pela API, mapeado no load balancer do k3d"
  type        = number
  default     = 30000
}

variable "dashboard_node_port" {
  description = "NodePort exposto pelo dashboard, mapeado no load balancer do k3d"
  type        = number
  default     = 30001
}

variable "grafana_node_port" {
  description = "NodePort exposto pelo Grafana"
  type        = number
  default     = 30030
}

variable "kubeconfig_path" {
  description = "Caminho do kubeconfig gerenciado pelo k3d"
  type        = string
  default     = "~/.kube/config"
}

variable "repo_root" {
  description = "Caminho absoluto da raiz do repositório (para build das imagens Docker)"
  type        = string
  default     = ".."
}

variable "enable_monitoring" {
  description = "Instala kube-prometheus-stack (Prometheus + Grafana) via Helm"
  type        = bool
  default     = true
}
