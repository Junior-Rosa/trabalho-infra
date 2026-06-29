# ── Deploy da aplicação ──────────────────────────────────────────
# Os manifests da aplicação (Postgres, Redis, API, worker, dashboard)
# continuam versionados como YAML simples em ../k8s — são a parte que
# muda com mais frequência durante o desenvolvimento. O Terraform só
# garante que eles sejam aplicados de forma reprodutível, no cluster
# certo, depois que a infraestrutura (cluster + namespace) já existe.
data "kubectl_path_documents" "app_manifests" {
  pattern = "${var.repo_root}/k8s/*.yaml"
}

resource "kubectl_manifest" "app" {
  for_each  = toset(data.kubectl_path_documents.app_manifests.documents)
  yaml_body = each.value

  depends_on = [kubernetes_namespace.leaderboard]
}
