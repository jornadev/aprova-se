# Testes de carga do TCC: AWS × Azure × GCP

Scripts e dados dos testes de carga do TCC "Análise comparativa de desempenho e custo de uma aplicação SaaS na AWS, Azure e Google Cloud" (Ciência da Computação, URI Santiago), de Henrique Jornada Martinuzzi e Gustavo Girardon dos Reis.

A aplicação testada (Aprova-se, Spring Boot 3.2.5 + PostgreSQL 16) não está neste repositório.

## Testes
- 1.000, 5.000 e 10.000 usuários virtuais simultâneos, com tempo de pensamento aleatório de 20 a 40 s após cada requisição.
- 3 ciclos de 5 requisições por usuário, ramp-up de 60 s e 3 rodadas por cenário, totalizando 720.000 requisições por provedor.
- Execução em 30–31/10/2026, na região de São Paulo de cada provedor.
- VM da aplicação com 2 vCPU/8 GB, VM do JMeter com 2 vCPU/16 GB e PostgreSQL gerenciado com 4 vCPU/16 GB.

## Scripts (`scripts/`)
| Arquivo | Função |
|---|---|
| `seed.py` | Cria a massa de dados pela API (250 usuários, 5 disciplinas e 50 sessões cada) |
| `tokens.py` | Gera os tokens JWT usados pelo JMeter, sem login durante a carga |
| `reset.sql` | Restaura a massa de dados antes de cada rodada |
| `aprovase-pausa.jmx` | Plano do Apache JMeter 5.6.3 |
| `run-pausa.sh` | Executa os cenários e as rodadas |
| `coleta-vm.sh`, `coleta-db.sh` | Coletam métricas das VMs (a cada 5 s) e do banco (a cada 15 s) |
| `analyze.py` | Calcula erros, percentis, throughput e custo por 1.000 requisições |
| `pausa_metricas.py` | Resume a CPU, as conexões e a memória por cenário |

## Dados (`results/`)
| Pasta | Conteúdo |
|---|---|
| `<provedor>-pausa` | 1.000 e 5.000 usuários |
| `aws-pausa-tomcat`, `azure-pausa-tomcat` | 10.000 usuários, com o limite de conexões do Tomcat ajustado |
| `gcp-pausa-timeout` | 10.000 usuários no GCP, com Tomcat ajustado e timeout de resposta de 300 s (resultado usado) |
| `gcp-pausa-tomcat` | 10.000 usuários no GCP, com timeout de 60 s (evidência dos erros por timeout) |

Cada pasta tem:
- `rN_XXXXXu.jtl.gz`: uma linha por requisição, na saída do JMeter;
- `resumo.csv` e `analise.txt`: resultados por rodada;
- `execucoes.csv`: horários das execuções;
- `maquinas/`: `sar`, conexões, JVM e `pg_stat_database`;
- `nuvem/`: CPU do banco pela métrica nativa do provedor.

`results/pausa_metricas.csv` reúne a utilização de recursos por cenário.

Para reproduzir as tabelas, use Python 3, sem dependências externas:

```
python3 scripts/analyze.py aws-pausa azure-pausa gcp-pausa aws-pausa-tomcat azure-pausa-tomcat gcp-pausa-timeout
python3 scripts/pausa_metricas.py
```

Os percentis são calculados sobre todas as requisições. Os relatórios HTML do JMeter usam só as últimas 20.000 amostras e, por isso, não foram incluídos.

## Privacidade
Endereços IP, nomes de máquinas e identificadores de contas foram removidos. O host da aplicação aparece como `app`. Nenhuma senha, token ou chave está incluída. Os recursos de nuvem foram excluídos após os testes.
