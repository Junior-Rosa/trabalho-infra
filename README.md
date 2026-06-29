# Placar de Torneio — App multi-serviço com Terraform, CI/CD e observabilidade

Aplicação de placar/ranking de torneio com 4 serviços: **dashboard** (React/Nginx),
**api** (Flask), **worker** (Flask + consumidor de fila) e os dados (**Redis** para
ranking em tempo real + fila de eventos, **Postgres** para persistência histórica).
Executa em cluster **Kubernetes local (k3d)**, com infraestrutura provisionada por
**Terraform**, validada em **GitHub Actions**, e observada via métricas
**Prometheus**/**Grafana**.

## Arquitetura

```
dashboard (React/Nginx, NodePort 30001)
   │  SSE (/sse/ranking)
   ▼
worker (Flask, replicas:1) ──consome fila──┐
   │  upsert                                │
   ▼                                        │
postgres (StatefulSet, PVC 2Gi)             │
                                             │
api (Flask, replicas:2, NodePort 30000) ────┘
   │  zincrby / rpush
   ▼
redis (Deployment, replicas:1)

kube-prometheus-stack (namespace monitoring)
   Prometheus ── scrape (annotations prometheus.io/*) ── api, worker
   Grafana (NodePort 30030) ── dashboard "Leaderboard - API e Worker" via sidecar
```

Fluxo de uma partida: `POST /match` na API → grava no Redis (sorted set, leitura
rápida do ranking) → enfileira evento (`match:events`) → worker consome e persiste
em `matches`/`players` no Postgres → dashboard lê o ranking via SSE servido pelo
worker.

## Estrutura do repositório

```
api/, worker/, dashboard/     código da aplicação
k8s/                          manifests Kubernetes da aplicação (sem Namespace)
terraform/                    infraestrutura: cluster k3d, namespace, deploy dos
                               manifests de k8s/, stack de observabilidade
.github/workflows/            CI: testes da app, validação de k8s, validação de terraform
docker-compose.yml            ambiente local sem Kubernetes (dev rápido)
```

## Como rodar

```bash
cd terraform
terraform init

# 1ª aplicação: cria o cluster k3d antes de qualquer recurso que precise dele
# (não existe provider Terraform nativo para k3d, então o cluster nasce via
#  local-exec; o restante do plano depende do kubeconfig que essa etapa gera)
terraform apply -target=null_resource.k3d_cluster -target=null_resource.build_and_import_images

# 2ª aplicação: cria namespace, aplica k8s/ e instala o kube-prometheus-stack
terraform apply
```

```bash
terraform output
# api_url       = http://localhost:30000
# dashboard_url = http://localhost:30001
# grafana_url   = http://localhost:30030   (admin / admin)
```

Destruir tudo: `terraform destroy` (apaga o cluster k3d inteiro).

## Evidência de execução (rodado nesta máquina)

```
$ kubectl get pods -n leaderboard
NAME                        READY   STATUS    RESTARTS   AGE
api-5749c5dc5b-sslgs        1/1     Running   0          4m
api-5749c5dc5b-xzq8d        1/1     Running   0          4m
dashboard-cb97cf454-dzn6h   1/1     Running   0          4m
postgres-0                  1/1     Running   0          4m
redis-5559b478d4-ks74l      1/1     Running   0          4m
worker-67cc8b9ffd-zvcph     1/1     Running   0          4m

$ curl -X POST localhost:30000/match -d '{"player1":"ana","player2":"bia","winner":"ana"}'
{"points":{"ana":3,"bia":0},"status":"ok"}
$ curl localhost:30000/ranking
[{"player":"ana","score":3},{"player":"bia","score":0}]

$ curl -s http://localhost:9090/api/v1/query?query=up | ...
api 1
worker 1
kube-prometheus-stack-prometheus 1
...

$ curl -u admin:admin localhost:3001/api/search?query=Leaderboard
[{"uid":"leaderboard-app","title":"Leaderboard - API e Worker", ...}]
```

Confirma: cluster k3d criado por Terraform, todos os pods saudáveis, API
respondendo e persistindo via fila, Prometheus com `up=1` para os jobs `api` e
`worker` (auto-descoberta pelas annotations `prometheus.io/scrape`), e o
dashboard do Grafana carregado automaticamente pelo sidecar a partir do
ConfigMap aplicado pelo Terraform.

`kubeconform -strict` validou os 11 recursos em `k8s/*.yaml` (0 inválidos).

---

## Respostas

### 1. Qual parte da sua solução passou a ser responsabilidade do Terraform e por quê?

Terraform ficou responsável pela **infraestrutura de plataforma**, não pela
lógica da aplicação:

- **Ciclo de vida do cluster k3d** (`terraform/k3d.tf`): criar e destruir o
  cluster, mapear as portas do NodePort, importar as imagens Docker buildadas
  localmente. Isso elimina o passo manual "lembrar de rodar `k3d cluster
  create` com os parâmetros certos" — fica reprodutível e versionado.
- **Namespace e aplicação dos manifests de `k8s/`** (`namespace.tf`, `app.tf`):
  o Terraform aplica todo o conteúdo de `k8s/*.yaml` via `kubectl_manifest`,
  então `terraform apply` é o único comando necessário para subir a app —
  sem depender de alguém rodar `kubectl apply -f k8s/` na ordem certa.
- **Stack de observabilidade** (`observability.tf`): Prometheus + Grafana via
  Helm, incluindo o dashboard do Grafana como `ConfigMap`. Ficou em Terraform
  e não em `k8s/` porque é infraestrutura *genérica de cluster* (serviria
  para qualquer app), enquanto `k8s/` guarda só o que é específico desta
  aplicação.

O que **não** foi para Terraform: o conteúdo dos manifests da aplicação em
si (Deployments/Service/Secret/StatefulSet de api/worker/dashboard/redis/
postgres) continua como YAML simples em `k8s/`, porque muda com frequência
durante o desenvolvimento e é mais natural revisar como YAML do que como HCL
gerado. Terraform só garante que esse YAML seja aplicado de forma
consistente.

### 2. Quais validações foram automatizadas no GitHub Actions e quais testes foram criados para a aplicação e o que eles garantem?

Três workflows, cada um cobrindo uma camada:

- **`app-tests.yml`** — `pytest` para `api/` e `worker/` (Redis mockado com
  `fakeredis`, sem dependência de Postgres real) + build das 3 imagens
  Docker. Os testes garantem: validação de payload (`player1`/`player2`
  obrigatórios), cálculo correto de pontos (vitória=3/0, empate=1/1),
  enfileiramento do evento para o worker, exposição do `/metrics` em
  formato Prometheus, e a lógica de persistência do worker (`persist_event`
  monta o INSERT/UPSERT certo, incluindo `ON CONFLICT` do Postgres).
- **`k8s-validate.yml`** — `kubeconform -strict` valida todo `k8s/*.yaml`
  contra o schema oficial do Kubernetes (detecta campo errado, indentação
  que gera objeto inválido, apiVersion obsoleta). Em seguida, um job sobe um
  **cluster k3d real dentro do CI**, builda as imagens, aplica os manifests,
  espera o rollout de cada Deployment/StatefulSet e faz um smoke test real
  (`POST /match`, `GET /ranking`, `GET /metrics`) — garante que os manifests
  não só são sintaticamente válidos, mas produzem um cluster funcional.
- **`terraform.yml`** — `terraform fmt -check`, `terraform validate` e
  `tflint`, garantindo que a infraestrutura está formatada de forma
  consistente e sintaticamente correta antes de qualquer `apply` real.

### 3. Quais métricas foram escolhidas e por que elas são relevantes para o tema da aplicação? Como o dashboard no Grafana ajuda a entender o comportamento do sistema?

Métricas de negócio (o que o tema "torneio" precisa):
- `api_matches_registered_total` — quantas partidas estão sendo registradas;
  é o indicador direto de uso da aplicação.
- `worker_events_processed_total` / `worker_events_failed_total` — quantos
  eventos da fila foram persistidos com sucesso vs. falharam; revela se o
  pipeline assíncrono (Redis → worker → Postgres) está saudável, já que API
  e persistência são desacopladas.
- `api_match_events_queue_length` / `worker_match_events_queue_length` —
  tamanho da fila `match:events`; se crescer sem parar, o worker está mais
  lento que a chegada de partidas (sinal de represamento).

Métricas de infraestrutura/SRE:
- `api_http_requests_total` (por endpoint/status) e
  `api_http_request_duration_seconds` (histograma) — tráfego e latência por
  rota, base para detectar degradação.
- `api_redis_errors_total` — falhas de comunicação com o Redis, que é
  dependência crítica de toda escrita.
- `up` (do Prometheus) por job `api`/`worker` — se a instância está sendo
  raspada e respondendo.

O dashboard do Grafana (`terraform/dashboards/leaderboard.json`, carregado
automaticamente via sidecar) junta essas séries em painéis de
taxa/latência/erro lado a lado, isso transforma números isolados em
**comportamento ao longo do tempo**: dá para ver, por exemplo, se um pico de
`api_matches_registered_total` correlaciona com aumento da fila e da
latência — o que olhando métrica por métrica em `/metrics` cru seria muito
mais lento de perceber.

### 4. Se sua aplicação falhar em produção, quais sinais observáveis ajudariam a identificar a causa?

- **API retorna 5xx / `api_http_requests_total{status=~"5.."}` sobe** →
  olhar `api_redis_errors_total`: se subir junto, o problema é Redis
  indisponível, não a API em si.
- **Fila crescendo (`*_match_events_queue_length` sem parar de subir)** com
  `worker_events_processed_total` parado → worker travado ou caiu (checar
  `kubectl get pods -n leaderboard`, `RESTARTS`, `kubectl logs deploy/worker`).
- **`worker_events_failed_total` subindo** → Postgres rejeitando escrita
  (conexão, schema, disco do PVC cheio) — logs do worker mostram a exceção
  exata (`except Exception as e: print(...)`).
- **Latência `api_http_request_duration_seconds` p95 subindo sem erro** →
  provavelmente contenção no Postgres/Redis ou CPU/memória do pod (correlacionar
  com métricas de `kube-state-metrics`/`node-exporter`, já instalados pelo
  `kube-prometheus-stack`).
- **`up{job="api"} == 0` ou `up{job="worker"} == 0`** → pod não está sendo
  raspado: crashloop, probe de readiness falhando, ou rede; primeiro lugar a
  olhar é `kubectl describe pod` e os `Events`.
- **Dashboard parado mas API ok** → como o dashboard consome SSE diretamente
  do worker, isolar se o problema é a conexão SSE (`worker` Service) e não a
  API.

### 5. Que melhorias futuras você faria no pipeline ou na infraestrutura?

- Trocar o `null_resource` + `local-exec` do `k3d.tf` por uma execução
  totalmente declarativa (ex.: Crossplane ou um provider k3d mais maduro),
  hoje esse pedaço é o ponto mais "script disfarçado de Terraform" do
  projeto e quebra o `terraform apply` em duas etapas.
- `ServiceMonitor`/`PodMonitor` do Prometheus Operator em vez de
  `additionalScrapeConfigs` hardcoded — mais idiomático no ecossistema
  kube-prometheus-stack e versionável junto do Deployment de cada serviço.
- Alertas no Prometheus/Alertmanager para os sinais da pergunta 4 (fila
  crescendo, `worker_events_failed_total` > 0, `up == 0`) em vez de depender
  de alguém olhar o dashboard.
- Pipeline de CD: hoje o CI só valida; o próximo passo natural é publicar as
  imagens em um registry e ter um job que aplica `terraform apply` num
  ambiente de staging real a cada merge em `main`.
- Mover senhas de `k8s/postgres-secret.yaml` e do Grafana
  (`adminPassword = "admin"`) para um gerenciador de segredos (Vault/Sealed
  Secrets) — hoje estão em texto plano no repositório, aceitável só para o
  ambiente local de estudo.
- Testes de carga (ex. k6) no pipeline de CI contra o cluster k3d efêmero do
  `smoke-test-k3d`, para detectar regressão de performance antes do merge.
