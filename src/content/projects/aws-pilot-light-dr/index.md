---
title: "AWS Pilot Light 멀티리전 재해복구"
description: "가상 티켓팅 서비스(MAU 10,000)를 대상으로 서울, 도쿄 2개 리전의 DR을 설계하고 구축했습니다."
summary: "RTO 15분, RPO 5분 이내. Warm Standby 대비 평시 비용 98% 절감"
status: done
started: 2025-12-01
ended: 2026-02-01
role: "5명 팀에서 보안, 백업, DR 테스트 담당. 2025년 12월 ~ 2026년 2월"
result: |-
  RTO 15분, RPO 5분 이내.
  같은 조건의 Warm Standby 대비 평시 비용 98% 절감.
  7일 운영 중 프랑스발 해킹 시도 23건 차단.
repo: https://github.com/playdelaybluelay-stack/aws-pilot-light-dr
---

## 수행내역

- 세 가지 DR 전략의 비용과 RTO를 비교표로 정리해 팀이 Pilot Light로 합의하게 했습니다.
- ALB마다 두던 WAF를 CloudFront 단일 진입점의 Custom WAF로 모아 공격 표면과 관리 지점을 줄였습니다.
- Terraform으로 2개 리전 약 50개 리소스를 코드로 관리하고, GitHub Actions OIDC로 저장소에서 장기 자격증명을 없앴습니다.
- Step Functions와 Slack 승인으로 DR 전환을 반자동화했습니다.
- 개인 고도화로 인증을 Cognito로 옮기고, DR 리전 User Pool에 사용자를 미리 복제해 재해 시 비밀번호 재설정 한 번으로 인증이 복구되게 했습니다.
