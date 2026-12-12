# LLM 법령 계산 정확도 실험 (논문용)

질문: AI 비서가 한국 소비자·노동 법령 계산을 얼마나 틀리는가, 계산 엔진을 붙이면 얼마나 줄어드는가.

- `make_questions.py` — 손계산 검증 사례(`cases/*.json`, 108건)를 말로 묻는 질문 96개로 바꾼다. 계산을 거절해야 하는 사례는 뺐다.
  `temporal: true`는 해마다 값이 바뀌는 규칙(최저임금, 시외버스 환불) 17문항.
- `run_eval.py` — OpenAI 호환 API로 모델에 묻고 채점한다. 키는 환경 변수로만 받는다.
  `--fake engine`(100% 나와야 정상), `--fake zero`로 채점기를 먼저 점검한다.

## 실행 (키는 본인이 터미널에서 직접 넣기)

```
export LLM_BASE_URL=https://api.groq.com/openai/v1
export LLM_MODEL=llama-3.3-70b-versatile
read -s LLM_API_KEY && export LLM_API_KEY   # 화면에 안 보이게 입력
python bench/llm/run_eval.py --limit 5
python bench/llm/run_eval.py
```

## 주의

- 실험 대상 모델로 이 저장소를 만든 AI(Claude)는 쓰지 않는다. 문제를 만든 쪽이 풀면 결과가 오염된다.
- 정답은 엔진 값이며, 엔진은 손계산 108건과 일치함을 시험으로 확인했다. 그래도 정답 자체가 틀릴 수 있으니, 모델이 틀린 문항은 사람이 원문을 다시 보고 판정한다.
- 조건 B(모델 + 엔진 도구)는 아직 없다.
