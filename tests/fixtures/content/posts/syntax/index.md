---
title: "문법 점검: 모든 문법을 담은 글"
description: "테스트에서만 쓰는 글. 배포되지 않는다."
date: 2026-12-18
category: "설계"
tags: ["점검/문법", "AWS"]
project: "llm-gateway"
milestone: "M1"
---

본문에는 **굵게**, *기울임*, ~~취소선~~, ==형광펜==, `인라인 코드`를 쓴다.
한 줄 줄바꿈도 그대로 보인다. 인라인 각주^[각주 **안의** 굵게]와 일반 각주[^1], #점검/문법 태그도 있다. ^first

[첫 문단으로](#^first) 이동한다. 요금은 `$5`처럼 코드에 둔다.

[^1]: 일반 각주.

## 할 일과 콜아웃

- [x] 비용 비교표 만들기
- [ ] 전환 시간 재기
  - 들여 쓴 항목

1. 첫째
2. 둘째

> [!info]
> 제목 없는 콜아웃.

> [!warning] 직접 단 제목
> 바깥 내용.
> > [!bug] 안쪽
> > 중첩된 내용.

> [!tip]- 접어 둔 콜아웃
> 눌러야 보인다.

> [!example]+ 펼쳐 둔 콜아웃
> 처음부터 보인다.

## 표와 인용

| 기준 | 클러스터 안 Pod | 호스트 |
|---|---|---:|
| GPU | 쓰기 어렵다 | 바로 쓴다 |
| 재시작 | 쿠버네티스가 맡는다 | 직접 챙긴다 |

^compare

> 인용문은 왼쪽 선과 옅은 색으로 구분한다.

---

## 코드

```console
$ kubectl get pods -n gateway
NAME                  READY   STATUS
api-7c9d5b6f4-x2k8p   1/1     Running
```

```yaml
spec:
  replicas: 2   # 노드 장애 실험용
```

```diff
- maxConnections: 10
+ maxConnections: 50
```

```
==언어 이름이 없는 코드==
```

## 수식과 다이어그램

가용성은 $A = \frac{MTBF}{MTBF + MTTR}$ 로 구한다.

$$
A = \frac{MTBF}{MTBF + MTTR}
$$

```mermaid
graph LR
  사용자 --> 게이트웨이 --> 큐
```

## HTML과 이미지

<details><summary>HTML로 쓴 접기</summary>안쪽 내용</details>

누르는 키는 <kbd>Ctrl</kbd>이다.

![크기를 줄인 그림|300](./picture.png)

https://docs.example.com/very/long/path/that/keeps/going/without/any/break/at/all/and/then/some/more
