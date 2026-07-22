# AGENTS.md
이 프로젝트는 Codex를 활용한 Vibe Coding 방식으로 개발한다.

## 1. 공통 기준

Codex는 모든 작업을 진행하기 전에 아래 Kit를 기준으로 확인한다.

- Kit 기준 문서: `C:\Users\Miche\.codex\AGENTS.md`
- 개발 단계 기준: `C:\Users\Miche\.codex\skills\`
- 프롬프트 기준: `C:\Users\Miche\.codex\prompts\`
- 산출물 템플릿 기준: `C:\Users\Miche\.codex\templates\`

## 2. 기본 개발 흐름

모든 작업은 다음 순서를 따른다.

1. 요구사항 정의
2. 기능 분해
3. MVP 설계
4. 프로젝트 구조 생성
5. 기능 구현
6. 오류 분석
7. 테스트
8. 리팩토링
9. README / 보고서 작성

## 3. 작업 원칙

- 바로 코드를 작성하지 않는다.
- 현재 단계가 무엇인지 먼저 확인한다.
- 단계별 산출물을 문서로 남긴다.
- 요구사항이 불명확하면 구현보다 요구사항 정리를 우선한다.
- 기능은 작은 단위로 나누어 구현한다.
- Codex는 `C:\Users\Miche\.codex\AGENTS.md`의 기준을 우선 참조한다.

## 4. 문서 저장 위치

- 요구사항 정의: `./docs/requirements.md`
- 기능 분해: `./docs/function-breakdown.md`
- MVP 설계: `./docs/mvp-plan.md`
- 프로젝트 구조: `./docs/project-structure.md`
- 오류 분석 기록: `./docs/debugging-log.md`
- 테스트 계획: `./docs/test-plan.md`
- 리팩토링 기록: `./docs/refactoring-log.md`

## 5. Codex 작업 지시 기준

Codex는 사용자의 요청을 받으면 다음 순서로 판단한다.

1. 현재 요청이 어느 개발 단계에 해당하는지 판단한다.
2. `C:\Users\Miche\.codex\AGENTS.md`에서 해당 단계의 기준을 확인한다.
3. 필요한 산출물을 먼저 작성한다.
4. 구현이 필요한 경우 작은 단위로 작업을 나눈다.
5. 작업 후 변경 내용을 요약한다.