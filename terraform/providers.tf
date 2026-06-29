provider "kubernetes" {
  config_path    = var.kubeconfig_path
  config_context = local.kube_context
}

provider "helm" {
  kubernetes {
    config_path    = var.kubeconfig_path
    config_context = local.kube_context
  }
}

provider "kubectl" {
  config_path      = var.kubeconfig_path
  config_context   = local.kube_context
  load_config_file = true
}
