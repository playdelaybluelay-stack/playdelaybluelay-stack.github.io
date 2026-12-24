---
title: "온프레미스 3-Tier 인프라"
description: "VMware와 Vagrant로 VM 5대, 라우터 5대를 구성해 Web, WAS, DB, Shared 네 티어를 물리적으로 나눴습니다."
summary: "라우터 5대, VM 5대로 티어를 나누고 HAProxy 자동 전환까지 확인"
status: done
started: 2025-10-01
ended: 2025-11-01
role: "1인. 2025년 10월 ~ 11월, 3주"
result: "HAProxy Primary를 내렸을 때 Secondary가 자동으로 넘겨받는 것을 확인."
repo: https://github.com/playdelaybluelay-stack/onprem-3tier-infra
---

## 수행내역

- 라우터를 2단으로 두어 외부와 내부 트래픽의 책임을 나누고, 티어별 ACL과 OSPF 동적 라우팅을 적용했습니다. 노드를 늘려도 정적 라우팅을 손으로 고칠 필요가 없습니다.
- HAProxy를 Primary와 Secondary로 이중화해 단일 장애점을 없앴습니다.
- MySQL을 비동기 Master, Replica로 복제해 읽기와 쓰기 경로를 나눴습니다. 복제 지연은 약 5분에서 안정됐습니다.
- 이후 같은 구성을 [Docker Compose로 옮기고](https://github.com/playdelaybluelay-stack/3tier-docker-ops) Bash, Python으로 헬스체크와 장애 탐지를 자동화했습니다.
