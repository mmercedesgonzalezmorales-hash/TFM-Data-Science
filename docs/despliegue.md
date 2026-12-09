# Despliegue

## Qué se despliega

| Recurso | Fichero | Qué hace |
|---|---|---|
| `Namespace` `zonas-tensionadas` | `deploy/k8s/namespace.yaml` | aísla los recursos del proyecto |
| `Deployment` `zt-api` | `deploy/k8s/deployment.yaml` | 2 réplicas de la API (`zt-api`, puerto 8000) con el modelo champion; usuario sin privilegios; `readinessProbe` y `livenessProbe` HTTP en `/health`; límites de CPU y memoria |
| `Service` `zt-api` | `deploy/k8s/service.yaml` | expone la API en el puerto 80 del clúster y en el `NodePort` 30080 |
| `CronJob` `zt-lote-trimestral` | `deploy/k8s/cronjob.yaml` | cada trimestre (día 15 de enero, abril, julio y octubre, 06:00): `zt-preparar && zt-predecir && zt-monitorizar` |
| `kustomization.yaml` | `deploy/k8s/` | agrupa todo para `kubectl apply -k` |

La imagen es la del `Dockerfile` (`tfm-zonas-tensionadas:1.0.0`). Para usar la publicada en Docker Hub:
`cd deploy/k8s && kustomize edit set image tfm-zonas-tensionadas=<usuario>/tfm-zonas-tensionadas:v1.0.0`.

## Cómo se aplica

```bash
docker build -t tfm-zonas-tensionadas:1.0.0 .
kind create cluster --name zt                                  # o cualquier clúster con acceso a la imagen
kind load docker-image tfm-zonas-tensionadas:1.0.0 --name zt
kubectl apply -k deploy/k8s
kubectl -n zonas-tensionadas rollout status deployment/zt-api
```

## Cómo se verifica

```bash
kubectl -n zonas-tensionadas get deploy,pods,svc,cronjob          # 2/2 réplicas Ready
kubectl -n zonas-tensionadas port-forward svc/zt-api 8080:80 &
curl http://localhost:8080/health                                 # {"estado":"ok","modelo_version":"v3",...}
curl -X POST http://localhost:8080/predict -H 'Content-Type: application/json' -d @deploy/ejemplo_peticion.json
kubectl -n zonas-tensionadas create job lote-manual --from=cronjob/zt-lote-trimestral
kubectl -n zonas-tensionadas wait --for=condition=complete job/lote-manual --timeout=600s
kubectl -n zonas-tensionadas logs job/lote-manual                 # logs JSON del lote
```

**Evidencia de ejecución real:** el job `despliegue` de `.github/workflows/ci.yml` hace exactamente estos pasos en
cada push sobre un clúster efímero de kind: aplica los manifiestos, espera al rollout, llama a `/health` y `/predict` a
través del `Service` y lanza el `CronJob`, esperando a que el job termine con éxito. El historial de runs en la pestaña
*Actions* del repositorio es la evidencia de que el despliegue funciona.

## Sin Kubernetes

`docker compose up -d api` levanta la API con su health check y `docker compose --profile lote run --rm lote` ejecuta
el lote (ver `docker-compose.yml`). En local, sin contenedores: `zt-api` y `sh scripts/pipeline_completo.sh`.
