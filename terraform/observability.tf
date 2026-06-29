# ── Stack de observabilidade (Prometheus + Grafana) ──────────────
# Diferente dos manifests da aplicação, a stack de monitoramento é
# infraestrutura de plataforma: não muda por feature, é a mesma para
# qualquer app no cluster. Por isso vem de um chart Helm gerenciado
# pelo Terraform, e não de YAML versionado junto da aplicação.
resource "kubernetes_namespace" "monitoring" {
  count = var.enable_monitoring ? 1 : 0

  depends_on = [null_resource.k3d_cluster]

  metadata {
    name = "monitoring"
  }
}

resource "helm_release" "kube_prometheus_stack" {
  count = var.enable_monitoring ? 1 : 0

  name             = "kube-prometheus-stack"
  repository       = "https://prometheus-community.github.io/helm-charts"
  chart            = "kube-prometheus-stack"
  namespace        = kubernetes_namespace.monitoring[0].metadata[0].name
  create_namespace = false
  wait             = true
  timeout          = 600

  # Footprint reduzido: cluster k3d local não precisa de alertmanager
  # nem de alta retenção/HA — só Prometheus + Grafana para visualizar
  # as métricas instrumentadas na API e no worker.
  values = [
    yamlencode({
      alertmanager = { enabled = false }
      prometheus = {
        prometheusSpec = {
          retention                               = "6h"
          podMonitorSelectorNilUsesHelmValues     = false
          serviceMonitorSelectorNilUsesHelmValues = false
          # Descobre os pods da API/worker via annotations prometheus.io/scrape
          additionalScrapeConfigs = [
            {
              job_name = "leaderboard-pods"
              kubernetes_sd_configs = [
                { role = "pod", namespaces = { names = [var.namespace] } }
              ]
              relabel_configs = [
                {
                  source_labels = ["__meta_kubernetes_pod_annotation_prometheus_io_scrape"]
                  action        = "keep"
                  regex         = "true"
                },
                {
                  source_labels = ["__meta_kubernetes_pod_annotation_prometheus_io_path"]
                  action        = "replace"
                  target_label  = "__metrics_path__"
                  regex         = "(.+)"
                },
                {
                  source_labels = ["__address__", "__meta_kubernetes_pod_annotation_prometheus_io_port"]
                  action        = "replace"
                  target_label  = "__address__"
                  regex         = "([^:]+)(?::\\d+)?;(\\d+)"
                  replacement   = "$1:$2"
                },
                {
                  source_labels = ["__meta_kubernetes_pod_label_app"]
                  action        = "replace"
                  target_label  = "job"
                }
              ]
            }
          ]
        }
      }
      grafana = {
        adminPassword = "admin"
        service = {
          type     = "NodePort"
          nodePort = var.grafana_node_port
        }
        sidecar = {
          dashboards = {
            enabled         = true
            searchNamespace = "ALL"
            label           = "grafana_dashboard"
          }
        }
      }
    })
  ]

  depends_on = [kubernetes_namespace.monitoring]
}

resource "kubernetes_config_map" "leaderboard_dashboard" {
  count = var.enable_monitoring ? 1 : 0

  metadata {
    name      = "leaderboard-dashboard"
    namespace = kubernetes_namespace.monitoring[0].metadata[0].name
    labels = {
      grafana_dashboard = "1"
    }
  }

  data = {
    "leaderboard.json" = file("${path.module}/dashboards/leaderboard.json")
  }

  depends_on = [helm_release.kube_prometheus_stack]
}
