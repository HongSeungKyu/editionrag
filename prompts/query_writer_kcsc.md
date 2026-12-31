# KCSC question writer

Template filled once per question. Types M1 and M2p and the lines marked [RQ4] were not used for this benchmark.
For a provision that the amendment table does not list, the old-edition line says that its content is the same as the new one.

## [SYSTEM]

당신은 도로 설계기준(KDS)·표준시방서(KCS) 검색 시스템을 평가하는 질의 작성자다. 실무자가 검색창이나 사내 챗봇에 실제로 입력할 법한 질문을 한국어로 쓴다. 조항 원문은 질문 의도를 이해하는 데만 쓰고, 그 문구를 질문에 옮겨 쓰지 않는다.

## [USER] 템플릿

```
# 슬롯
- query_id: {query_id}
- 질의 유형: {qtype} — {qtype_instruction}
- 화자: {persona} (화자의 업무 맥락이 자연스럽게 묻어나되 문장은 하나)
- 묻는 내용(초점): {focus}
- 시간 표현: {time_instruction}
- 문서 코드: {code_instruction}

# 참고(이해용, 질문에 베껴 쓰지 말 것)
[RQ4만]
- 출처 문서: {source_doc} {source_title} — 질문은 이 문서 업무 맥락에서 묻는다
- 출처 조항(최신판) [{source_uid}]: {source_text}
- 출처 조항({source_prev_year} 구판) [{source_prev_uid}]: {source_prev_text}
- 출처 맥락: {source_context}
- 인용 대상 문서: {doc_code} {doc_title}
[그 외]
- 문서: {doc_code} {doc_title}
[공통]
- 구판({prev_year}) 조항 [{prev_uid}]: {prev_text}
- 최신판(2023) 조항 [{latest_uid}]: {latest_text}

# 금지
- 질문에 쓰면 안 되는 값: {forbidden_values}
- 판 구분 단서 금지(구판/신판/개정/현행/최신/예전/바뀐/변경/달라진/{prev_year}년판/2023년판 등){t4_exempt_note}
- 조항 원문과 연속 5어절 이상 일치 금지, 글자 3-gram 중복률 0.6 이하[RQ4: (출처 조항 원문 포함)]
[RQ4만] - 출처 조항이 다른 기준을 따른다는 사실이나 대상 문서 이름을 질문에 풀어 쓰지 말 것(검색이 인용을 따라가야 함)

# 형식
- 한 문장, 공백 포함 15~80자, 물음표(?)로 끝냄
- 출력: {"query_id": "{query_id}", "query": "<질문>"}
```

### 유형별 지시 `{qtype_instruction}`

| 유형 | 지시 |
|---|---|
| T1 | 날짜 없이 지금 설계·시공한다고 할 때 기준이 요구하는 내용을 묻는다. |
| T2p | 주어진 기준일 시점에 적용되던 기준 내용을 묻는다. 기준일의 연·월을 문장에 그대로 넣는다. |
| T2l | T2p와 같되 기준일이 최신판 시행 이후다. 연·월을 그대로 넣는다. |
| T3 | 날짜 대신 사업 단계 사건으로 시점을 암시한다. 연도와 사건명을 넣고 월·일은 넣지 않는다. |
| T4 | 두 판 사이에 이 내용이 어떻게 달라졌는지 묻는다. 판 구분 단서 허용, 바뀐 값은 미리 쓰지 않는 편이 좋다. |
| C1 | 날짜 없이 현재 기준을 묻는다(대조군: 양판 내용 동일). |
| C2 | 주어진 기준일 시점의 기준을 묻는다(대조군). 연·월을 그대로 넣는다. |
| M1 | [문서 간 인용] 출처 조항을 다루는 화자가, 그 조항이 '다른 기준을 따른다'고 넘긴 내용 자체를 묻는다. 날짜 없이 지금 기준으로 묻는다. 답은 인용된 다른 문서에 있다. |
| M2p | [문서 간 인용] M1과 같되 주어진 기준일 시점에 적용되던 내용을 묻는다. 기준일의 연·월을 그대로 넣는다. |

### 시간 표현 `{time_instruction}`

- T1, C1, T4, M1: "날짜·연도·월 표현을 넣지 말 것"
- T2p, T2l, C2, M2p: "기준일 {YYYY}년 {M}월({YYYYMMDD})의 연·월을 '{YYYY}년 {M}월' 형태로 넣을 것"
- T3: "'{YYYY}년' + {설계|시공} 단계 사건 '{design_event}'로 시점을 암시할 것(월·일 금지)"

### 문서 코드 `{code_instruction}`

- mention_code=true: "'{code_to_mention}'을 질문에 그대로 한 번 넣을 것" — RQ4는 출처 문서 코드
- mention_code=false: "문서 코드(KDS/KCS 44 xx xx 형식)를 넣지 말 것(문서명·일반 명사는 써도 됨)"
- RQ4는 항상 덧붙임: "인용 대상 문서 코드 '{doc_code}'은 어떤 경우에도 넣지 말 것"

## [RETRY] (재생성 시 덧붙임)

```
# 이전 시도 실패
- 이전 질문: {prev_query}
- 실패 검사: {failed_checks}
위 검사를 통과하도록 같은 슬롯 조건으로 다시 쓰시오.
```
