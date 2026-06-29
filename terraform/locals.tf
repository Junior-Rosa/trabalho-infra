locals {
  kube_context = "k3d-${var.cluster_name}"
  images = {
    api       = "placar-api:latest"
    worker    = "placar-worker:latest"
    dashboard = "placar-dashboard:latest"
  }
}
