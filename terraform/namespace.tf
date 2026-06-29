resource "kubernetes_namespace" "leaderboard" {
  depends_on = [null_resource.build_and_import_images]

  metadata {
    name = var.namespace
  }
}
