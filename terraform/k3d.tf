# ── Cluster k3d ──────────────────────────────────────────────────
# Terraform é responsável pelo ciclo de vida do cluster: criar na
# apply, destruir na destroy. Não há provider oficial para k3d, então
# usamos local-exec encapsulando a CLI — mas o estado de "o cluster
# existe" passa a ser rastreado pelo Terraform, não por um script manual.
resource "null_resource" "k3d_cluster" {
  triggers = {
    cluster_name        = var.cluster_name
    api_node_port       = var.api_node_port
    dashboard_node_port = var.dashboard_node_port
    grafana_node_port   = var.grafana_node_port
  }

  provisioner "local-exec" {
    command = <<-EOT
      set -e
      if k3d cluster list -o json | grep -q "\"name\":\"${self.triggers.cluster_name}\""; then
        echo "Cluster ${self.triggers.cluster_name} já existe, reaproveitando."
      else
        k3d cluster create ${self.triggers.cluster_name} \
          --servers 1 --agents 1 \
          -p "${self.triggers.api_node_port}:${self.triggers.api_node_port}@loadbalancer" \
          -p "${self.triggers.dashboard_node_port}:${self.triggers.dashboard_node_port}@loadbalancer" \
          -p "${self.triggers.grafana_node_port}:${self.triggers.grafana_node_port}@loadbalancer" \
          --wait --timeout 120s
      fi
    EOT
  }

  provisioner "local-exec" {
    when    = destroy
    command = "k3d cluster delete ${self.triggers.cluster_name} || true"
  }
}

# ── Build e import das imagens da aplicação no cluster ──────────
resource "null_resource" "build_and_import_images" {
  depends_on = [null_resource.k3d_cluster]

  triggers = {
    api_dockerfile       = filesha256("${var.repo_root}/api/Dockerfile")
    api_app              = filesha256("${var.repo_root}/api/app.py")
    worker_dockerfile    = filesha256("${var.repo_root}/worker/Dockerfile")
    worker_app           = filesha256("${var.repo_root}/worker/worker.py")
    dashboard_dockerfile = filesha256("${var.repo_root}/dashboard/Dockerfile")
  }

  provisioner "local-exec" {
    command = <<-EOT
      set -e
      docker build -t ${local.images.api} ${var.repo_root}/api
      docker build -t ${local.images.worker} ${var.repo_root}/worker
      docker build -t ${local.images.dashboard} ${var.repo_root}/dashboard
      k3d image import ${local.images.api} ${local.images.worker} ${local.images.dashboard} -c ${var.cluster_name}
    EOT
  }
}
