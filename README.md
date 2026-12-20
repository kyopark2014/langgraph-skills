# MCP/SKILL을 이용한 Agent의 구현

Agent는 MCP뿐 아니라 [Skill](https://github.com/anthropics/skills)을 활용하여 다양한 기능을 편리하게 구현할 수 있습니다. 여기에서는 [LangGraph](https://www.langchain.com/langgraph)에서 Agent skill을 활용하는 방법에 대해 설명합니다. 전체적인 architecture는 아래와 같습니다. CloudFront - ALB - EC2로 Web UI(FastAPI + React)를 제공하고, LangGraph Agent에 MCP와 Skills 기능을 구현합니다.

<img width="900" alt="image" src="https://github.com/user-attachments/assets/7c94c9f7-36ec-458c-bdd2-6cabdca8b461" />

- **MCP**: 외부 도구(검색, Knowledge Base, 날씨 등)를 구조화된 tool로 제공
- **Skills**: `SKILL.md` 기반 절차·도메인 지침을 온디맨드로 로드 (`get_skill_instructions`)

## 설치

인프라(S3, CloudFront, Knowledge Base 등)는 [installer.md](./installer.md)를 참고해 배포할 수 있습니다.

```text
python installer.py
```

삭제는 `python uninstaller.py`입니다. 상세는 [installer.md](./installer.md)를 참고하세요.

### 사전 준비

1. AWS 환경을 잘 활용하기 위해서는 [AWS CLI를 설치](https://docs.aws.amazon.com/ko_kr/cli/v1/userguide/cli-chap-install.html)하여야 합니다. EC2에서 배포하는 경우에는 별도로 설치가 필요하지 않습니다. Local에 설치시는 아래 명령어를 참조합니다.

```text
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip" 
unzip awscliv2.zip
sudo ./aws/install
```

AWS credential을 아래와 같이 AWS CLI를 이용해 등록합니다.

```text
aws configure
```

2. 설치하다가 발생하는 각종 문제는 [Kiro-cli](https://aws.amazon.com/ko/blogs/korea/kiro-general-availability/)를 이용해 빠르게 수정합니다. 아래와 같이 설치할 수 있지만, Windows에서는 [Kiro 설치](https://kiro.dev/downloads/)에서 다운로드 설치합니다. 실행시는 셀에서 "kiro-cli"라고 입력합니다. (Windows 미지원)

```python
curl -fsSL https://cli.kiro.dev/install | bash
```

venv로 환경을 구성하면 편리하게 패키지를 관리합니다. 아래와 같이 환경을 설정합니다.

```text
python -m venv .venv
source .venv/bin/activate
```


3. [knowledge-base-with-s3-vector.md](./knowledge-base-with-s3-vector.md)에 따라 AWS의 완전관리형 RAG 서비스인 Knowledge Base를 설치합니다. Vector Store로 S3 Vector를 선택하면 embedding된 문서 정보가 Amazon S3에 저장되므로 매우 경제적입니다. 다만 성능을 최적화하기 원할때에는 S3 Vector 보다는 OpenSearch Serverless등을 활용합니다.

4. 인터넷 검색을 위하여 [Tavily Search](https://app.tavily.com/sign-in)에 접속하여 가입 후 API Key를 발급합니다. 이것은 tvly-로 시작합니다.  

5. git code를 다운로드합니다.

```text
git clone https://github.com/kyopark2014/langgraph-skills
```

6. 아래 명령어로 config.json을 생성합니다. 이때 앞에서 생성한 "S3 bucket name", "Knowledge Base ID", "Tavily API Key"을 입력합니다.

```text
python update_config.py
```

7. 다운로드 받은 github 폴더로 이동한 후에 아래와 같이 필요한 패키지를 추가로 설치 합니다.

```text
pip install -r requirement.txt
```

8. MCP `web_fetch`(`mcp-server-fetch-typescript`, Playwright 포함)로 웹을 markdown 등으로 가져오려면 저장소 루트에서 아래 명령으로 Node 패키지를 설치합니다.

```text
npm install
```

렌더된 HTML을 가져오는 도구를 쓸 때는 최초 한 번 `npx playwright install`으로 브라우저 바이너리를 설치해야 할 수 있습니다.

### 실행

```bash
./run_local.sh
```

브라우저: [http://localhost:8501](http://localhost:8501)

로컬에서는 User ID만 입력하면 됩니다. Cognito가 `config.json`에 있으면 기존처럼 ID/Password 로그인을 사용합니다.

## Skills

[Agent Skills](https://agentskills.io/specification)은 AI agent에게 특정 작업 수행 방법을 가르치는 재사용 가능한 지침 패키지입니다. Skill은 context를 효율적으로 관리하기 위해 **discovery → activation → execution** 과정을 거칩니다.

1. **Discovery**: agent가 관련 skill의 `name`과 `description`을 확인
2. **Activation**: `SKILL.md`의 instruction(본문)을 로드
3. **Execution**: 필요 시 referenced file을 읽거나 bundled code를 `execute_code` / `bash`로 실행

각 스킬은 `SKILL.md` 파일로 구성되며, YAML 프론트매터(`name`, `description`)와 상세 지침(워크플로, 코드 패턴 등)으로 이루어져 있습니다.

### Operation Architecture

```mermaid
flowchart TB
  subgraph UI["Web UI (server.py + React)"]
    M[Task / Chat]
    SKUI[Skill / MCP 선택]
  end

  subgraph LLM["Amazon Bedrock"]
    BR[Bedrock Runtime]
    CB["ChatBedrock (chat.get_chat)"]
  end

  subgraph Skills["Agent Skills (skill.py)"]
    SRC["skills/*/SKILL.md"]
    SM[SkillManager]
    BSP[build_skill_prompt]
    GSI[get_skill_instructions]
  end

  subgraph LangGraphStack["LangGraph Agent (langgraph_agent.py)"]
    RLA[run_langgraph_agent]
    CA[create_agent]
    SG[StateGraph]
    CM[call_model]
    TN[ToolNode]
    SC[should_continue]
    BT["Built-in: execute_code, write_file, read_file, bash, upload_file_to_s3, get_current_time"]
    MCPC[MultiServerMCPClient]
  end

  subgraph MCPServers["MCP Servers (mcp_config.py)"]
    T[tavily]
    R[knowledge base]
    AWS[aws documentation]
    WF[web_fetch / weather / trade info]
  end

  subgraph Storage["Artifacts / S3"]
    ART[artifacts/]
    S3[(S3)]
  end

  M --> RLA
  SKUI -->|skill_list| BSP
  SKUI -->|mcp_servers| MCPC
  RLA --> CA
  CA --> BSP
  CA --> MCPC
  RLA --> SG
  SG --> CM
  CM --> SC
  SC -->|tool_calls| TN
  TN --> CM
  CM --> CB
  CB --> BR
  TN --> BT
  TN --> GSI
  BSP -->|system_prompt| CM
  GSI --> SM
  SM --> SRC
  MCPC --> MCPServers
  BT --> ART
  BT --> S3
```

| 모드 | 모듈 | 설명 |
|------|------|------|
| 일상적인 대화 | `chat.general_conversation` | 대화 이력 + ChatBedrock 스트리밍 |
| RAG | `chat.run_rag_with_knowledge_base` | Bedrock Knowledge Base 검색(`retrieve`) 후 ChatBedrock으로 답변 생성 |
| **Agent** | `langgraph_agent.run_langgraph_agent` | LangGraph StateGraph + built-in tools + MCP + Skills (단일 턴) |
| **Agent (Chat)** | `langgraph_agent.run_langgraph_agent` | Agent와 동일 + LangGraph checkpointer로 대화 이력 유지 |
| 이미지 분석 | `chat.summarize_image` | ChatBedrock 멀티모달 (이미지 + 텍스트) 분석 |

### Progressive Disclosure

시스템 프롬프트에는 스킬의 **이름과 설명만** XML로 넣고, 상세 지침은 agent가 `get_skill_instructions`를 호출해 **필요할 때만** 로드합니다. 프롬프트 크기를 줄이면서도 여러 스킬을 선택적으로 쓸 수 있습니다.

```xml
<available_skills>
  <skill>
    <name>docx</name>
    <description>Word 문서(.docx) 생성/편집/분석 ...</description>
  </skill>
  <skill>
    <name>pdf</name>
    <description>PDF 파일 읽기/병합/분할/OCR/폼 처리 등</description>
  </skill>
</available_skills>
```

### 스킬의 구조

각 스킬은 `SKILL.md`가 핵심이며, 필요 시 `scripts/`, `references/`, `assets/` 등을 둡니다.

```text
application/skills/
├── docx/
│   ├── SKILL.md
│   └── scripts/
├── pdf/
│   └── SKILL.md
├── pptx/
│   └── SKILL.md
└── skill-creator/
    └── SKILL.md
```

`SKILL.md` 예 (프론트매터 + 본문):

```markdown
---
name: docx
description: Use this skill whenever the user wants to create, read, edit, or manipulate Word documents (.docx files). ...
---

# DOCX creation, editing, and analysis

## Overview
A .docx file is a ZIP archive containing XML files.
...
```

### 포함된 스킬

이 프로젝트는 `application/skills/` 아래 **베이스 스킬만** 사용합니다 (플러그인 스킬 없음).

| 스킬 | 설명 |
|------|------|
| docx | Word 문서 생성/편집/분석 |
| pdf | PDF 읽기/병합/분할/OCR/폼 처리 |
| pptx | PowerPoint 읽기/편집/생성 |
| xlsx | 스프레드시트 작업 |
| myslide | AWS 테마 프레젠테이션 생성 |
| ppt-translator | PPT 번역 |
| pdf2img | PDF → 이미지 |
| img2text | 이미지 → 텍스트(Bedrock 멀티모달) |
| skill-creator | 새 스킬 설계/패키징 가이드 |
| graphify | 지식 그래프 구축/조회 |
| tavily-search | Tavily 검색 스크립트 |
| retrieve | Bedrock Knowledge Base RAG |
| kma-weather / search-weather | 날씨 조회 |
| notion / gog | Notion / Google Workspace 가이드 |
| browser-use | 브라우저 자동화 |
| frontend-design | UI/프론트엔드 디자인 |
| memory-manager | MEMORY.md 기반 메모리 관리 |

활성화할 스킬은 `application/favorite_tools.json`의 `SKILL`과 Web UI Settings의 **Skill** 목록으로 선택합니다. MCP 기본 선택은 같은 파일의 `MCP`를 사용합니다.

### 스킬의 동작 흐름

[skill.py](./application/skill.py) 기준 흐름:

1. **스킬 탐색**: `SkillManager`가 `skills/*/SKILL.md`를 스캔해 레지스트리에 등록
2. **프롬프트 구성**: `build_skill_prompt(skill_info)`가 선택된 스킬의 이름/설명을 `<available_skills>` XML로 시스템 프롬프트에 포함
3. **지침 로드**: 관련 요청이면 agent가 `get_skill_instructions(skill_name)` 호출
4. **작업 수행**: 지침에 따라 `execute_code`, `bash`, `write_file` 등 실행 (MCP 도구와 병행 가능)
5. **결과 전달**: 산출물은 `artifacts/`에 두고, 설정 시 `upload_file_to_s3`로 URL 제공

### LangGraph에서 Skill 구현

#### 1) Agent 생성 (`create_agent`)

[langgraph_agent.py](./application/langgraph_agent.py)의 `create_agent`가 builtin + MCP + Skill을 한 번에 조립합니다. Skill Mode가 `Enable`일 때만 skill tool과 skill 프롬프트를 붙입니다.

```python
async def create_agent(mcp_servers: list, skill_list: list, history_mode: str = "Disable"):
    tools = get_builtin_tools()  # execute_code, write_file, read_file, bash, ...

    mcp_json = mcp_config.load_selected_config(mcp_servers)
    server_params = load_multiple_mcp_server_parameters(mcp_json)
    client = MultiServerMCPClient(server_params)
    mcp_tools = await client.get_tools()
    tools.extend(mcp_tools)

    if chat.skill_mode == "Enable":
        tools.extend(skill.get_skill_tools())  # get_skill_instructions
        skill_info = skill.get_skill_info(skill_list)
        system_prompt = skill.build_skill_prompt(skill_info)
    else:
        system_prompt = BASE_SYSTEM_PROMPT

    app = buildChatAgent(tools)  # or buildChatAgentWithHistory
    agent_config = {
        "recursion_limit": 100,
        "configurable": {
            "thread_id": chat.user_id,
            "tools": tools,
            "system_prompt": system_prompt,
        },
        "tools": tools,
        "system_prompt": system_prompt,
    }
    return app, agent_config
```

#### 2) Builtin tools

```python
def get_builtin_tools() -> list:
    tools = [execute_code, write_file, read_file, bash, get_current_time]
    if sharing_url or config.get("s3_bucket"):
        tools.append(upload_file_to_s3)
    return tools
```

`get_skill_instructions`는 builtin이 아니라 [skill.py](./application/skill.py)의 `get_skill_tools()`로 별도 추가됩니다.

```python
@tool
def get_skill_instructions(skill_name: str) -> str:
    """Load the full instructions for a specific skill by name."""
    manager = _get_manager()
    instructions = manager.get_skill_instructions(skill_name)
    if instructions:
        return instructions
    available = ", ".join(manager.registry.keys())
    return f"Skill '{skill_name}' not found. Available skills: {available}"
```

#### 3) SkillManager / 프롬프트

```python
@dataclass
class Skill:
    name: str
    description: str
    instructions: str
    path: str

class SkillManager:
    def __init__(self, skills_dir: str = SKILLS_DIR):
        self.registry: dict[str, Skill] = {}
        self._discover(skills_dir)

    def _discover(self, skills_dir: str):
        for entry in os.listdir(skills_dir):
            skill_md = os.path.join(skills_dir, entry, "SKILL.md")
            if os.path.isfile(skill_md):
                meta, instructions = self._parse_skill_md(skill_md)
                skill = Skill(
                    name=meta.get("name", entry),
                    description=meta.get("description", ""),
                    instructions=instructions,
                    path=os.path.join(skills_dir, entry),
                )
                self.registry[skill.name] = skill

def build_skill_prompt(skill_info: list) -> str:
    path_info = (
        f"## Paths ...\n"
        f"- WORKING_DIR: {WORKING_DIR}\n"
        f"- ARTIFACTS_DIR: {ARTIFACTS_DIR}\n"
    )
    skills_xml = get_skills_xml(skill_info)
    return f"{SKILL_SYSTEM_PROMPT}\n{path_info}\n{skills_xml}\n{SKILL_USAGE_GUIDE}"
```

#### 4) UI → Agent 호출

[app.py](./application/app.py)에서 Skill/MCP를 선택한 뒤 `chat.run_langgraph_agent`로 위임하고, 실제 실행은 `langgraph_agent.run_langgraph_agent`가 담당합니다.

```python
# app.py (Agent / Agent Chat)
response, image_url = asyncio.run(chat.run_langgraph_agent(
    query=prompt,
    mcp_servers=mcp_servers,
    skill_list=selected_skills,
    history_mode=history_mode,
    notification_queue=notification_queue,
))
```

```python
# chat.py — thin wrapper
async def run_langgraph_agent(query, mcp_servers, history_mode, notification_queue, skill_list=None):
    return await langgraph_agent.run_langgraph_agent(
        query=query,
        mcp_servers=mcp_servers,
        skill_list=skill_list or [],
        history_mode=history_mode,
        notification_queue=notification_queue,
    )
```

MCP/skill/skill_mode가 바뀌면 agent를 재생성하고, 같으면 캐시된 그래프를 재사용합니다.

### Skill 생성

[skill-creator](./application/skills/skill-creator/SKILL.md)를 선택하면 새 스킬 패키징을 안내합니다.

```text
├── SKILL.md              # 필수
│   ├── YAML frontmatter  # name, description (필수)
│   └── Markdown body     # 상세 지침 (필수)
└── Bundled Resources     # 선택
    ├── scripts/          # 실행 코드
    ├── references/       # 온디맨드 문서
    └── assets/           # 템플릿, 아이콘, 폰트 등
```

새 폴더를 `application/skills/<name>/`에 두고 `SKILL.md`를 추가하면 다음 앱 실행(또는 SkillManager 재생성) 시 UI 체크박스에 나타납니다.

## 배포하기

### EC2로 배포하기

아래와 같이 python, pip, git, boto3를 설치합니다.

```text
sudo yum install python3 python3-pip git docker -y
pip install "boto3>=1.43.32" "botocore>=1.43.32"
```

아래와 같이 git source를 가져옵니다.

```python
git clone https://github.com/kyopark2014/langgraph-skills
```

아래와 같이 installer.py를 이용해 설치를 시작합니다.

```python
cd langgraph-skills && python3 installer.py
```

인프라가 더이상 필요없을 때에는 uninstaller.py를 이용해 제거합니다.

```text
python uninstaller.py
```

공유 API 시크릿(`tavilyapikey`, `notionapikey` 등)은 기본적으로 삭제하지 않습니다. 상세는 [installer.md](./installer.md)를 참조하세요.

### 실행하기

AWS 환경을 잘 활용하기 위해서는 [AWS CLI를 설치](https://docs.aws.amazon.com/ko_kr/cli/v1/userguide/cli-chap-install.html)하여야 합니다. EC2에서 배포하는 경우에는 별도로 설치가 필요하지 않습니다. Local에 설치시는 아래 명령어를 참조합니다.

```text
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip" 
unzip awscliv2.zip
sudo ./aws/install
```

AWS credential을 아래와 같이 AWS CLI를 이용해 등록합니다.

```text
aws configure
```

설치하다가 발생하는 각종 문제는 [Kiro-cli](https://aws.amazon.com/ko/blogs/korea/kiro-general-availability/)를 이용해 빠르게 수정합니다. 아래와 같이 설치할 수 있지만, Windows에서는 [Kiro 설치](https://kiro.dev/downloads/)에서 다운로드 설치합니다. 실행시는 셀에서 "kiro-cli"라고 입력합니다. 

```python
curl -fsSL https://cli.kiro.dev/install | bash
```

venv로 환경을 구성하면 편리하게 패키지를 관리합니다. 아래와 같이 환경을 설정합니다.

```text
python -m venv .venv
source .venv/bin/activate
```

이후 다운로드 받은 github 폴더로 이동한 후에 아래와 같이 필요한 패키지를 추가로 설치 합니다.

```text
pip install -r requirements.txt
```

이후 아래와 같은 명령어로 Web UI를 실행합니다.

```bash
./run_local.sh
```

### MCP

필요한 MCP 설정은 아래를 참조합니다. 

- [Tavily](https://github.com/kyopark2014/mcp/blob/main/mcp-tavily.md): Tavily를 이용해 인터넷을 검색합니다. [installer.py](./installer.py)에서 공유 secret `tavilyapikey`로 설정한 뒤 [utils.py](./application/utils.py) / `config.json`에서 `TAVILY_API_KEY`로 활용합니다.

- [RAG](https://github.com/kyopark2014/mcp/blob/main/mcp-rag.md): Knowledge Base를 이용해 RAG를 활용합니다. IAM 인증을 이용하므로 별도로 credential 설정하지 않습니다.

- [web_fetch](https://github.com/kyopark2014/mcp/blob/main/mcp-web-fetch.md): playwright기반으로 url의 문서를 markdown으로 불러올 수 있습니다. 별도 인증이 필요하지 않습니다. 루트에서 `npm install`이 필요할 수 있습니다.

- [aws documentation](https://awslabs.github.io/mcp/servers/aws-documentation-mcp-server/): AWS 공식 문서 검색 (`uvx awslabs.aws-documentation-mcp-server`).

- [Notion](https://github.com/kyopark2014/mcp/blob/main/mcp-notion.md): Notion을 읽거나 쓸 수 있습니다. 공유 secret `notionapikey`를 사용합니다.

- [Slack](https://github.com/kyopark2014/mcp/blob/main/mcp-slack.md): Slack 내용을 조회하고 메시지를 보낼 수 있습니다. `SLACK_TEAM_ID`, `SLACK_BOT_TOKEN` / 공유 secret `slackapikey`로 설정합니다.

### Memory

Agent의 장기 기억은 [Amazon Bedrock AgentCore Memory](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/memory.html)를 사용할 수 있습니다. [installer.py](./installer.py)가 AgentCore Memory 역할·리소스를 생성합니다. 대화에서 추출된 사용자 선호도·프로파일은 namespace(기본값: `/users/{actor_id}`)에 저장되며, **Memory MCP는 조회 전용**으로 동작합니다. 저장(`record`)·삭제(`delete`)는 MCP에서 제공하지 않습니다.

관련 구현 패턴(동일 스택 참조):

- `mcp_server_memory.py`: MCP 서버 (`recall_memory` 도구 노출)
- `mcp_memory.py`: AgentCore Memory Retrieve/List/Get 호출
- `agentcore_memory.py`: memory id / actor / session / namespace 관리 및 대화 저장
- [mcp_config.py](./application/mcp_config.py): `memory` MCP 설정 (추가 시)

워크스페이스 Markdown 메모리용으로는 Skill `memory-manager`(`MEMORY.md`, `memory/*.md`)를 선택할 수 있습니다.

#### 활성화

Web UI Settings의 MCP 옵션에서 `memory`를 선택합니다(설정에 추가된 경우).

- **Memory MCP**: AgentCore 장기 기억을 `recall_memory`로 조회
- **memory-manager Skill**: 파일 기반 메모리 지침을 progressive disclosure로 로드

#### 도구: `recall_memory`

에이전트가 호출하는 MCP 도구는 `recall_memory`입니다. 지원 action은 다음과 같습니다.

| action | 설명 | 주요 인자 |
|--------|------|-----------|
| `retrieve` | 시맨틱 검색으로 관련 memory / 사용자 프로파일 조회 | `query` (필수) |
| `list` | 저장된 memory record 목록 조회 | `max_results`, `next_token` (선택) |
| `get` | ID로 특정 memory record 조회 | `memory_record_id` (필수) |

#### 동작 방식

1. **사용자 컨텍스트 로드**  
   MCP 환경의 `user_id`로 `load_memory_variables()`를 호출해 `memory_id`, `actor_id`, `session_id`, `namespace`를 가져옵니다.

2. **검색 namespace 구성** (`retrieve` / `list`)  
   사용자 기본 namespace, 프로파일 namespace `/users/{actor_id}`, Memory strategy namespace를 합칩니다.

3. **조회 및 병합**  
   각 namespace에 대해 AgentCore `retrieve_memory_records` / `list_memory_records`를 호출하고, 결과를 병합·중복 제거한 뒤 반환합니다.

4. **대화 저장(쓰기)은 MCP 밖**  
   앱이 대화 종료 후 short-term event를 기록하면, AgentCore strategy가 long-term record로 추출합니다. Memory MCP는 이렇게 쌓인 record를 **읽어 쓰는 역할만** 수행합니다.

```text
[대화] --(Memory Mode)--> create_event / strategy extraction
                                    |
                                    v
                         AgentCore Memory (namespace)
                                    ^
                                    |
[Agent] --recall_memory--> Memory MCP (retrieve / list / get)
```

### Telegram과 연동

[python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot)을 활용하여, polling 방식으로 Telegram 서버에 주기적으로 새 메시지를 확인하고, 메시지가 오면 `langgraph_agent.run_langgraph_agent`를 호출해 Agent 응답을 생성한 뒤 다시 Telegram으로 보내줍니다. 구현 예시는 [agent-skills telegram_bot.py](https://github.com/kyopark2014/agent-skills/blob/main/application/telegram_bot.py)를 참조해 `application/telegram_bot.py`로 가져올 수 있습니다.

Telegram Token을 아래와 같이 생성합니다. 

1. Telegram에서 [@BotFather](https://t.me/BotFather)와 대화 시작하거나, https://t.me/BotFather 에 접속합니다.
2. /newbot 명령 입력
3. Bot 이름 입력 (예: LangGraph Skills Bot)
4. 이후 BotFather가 제공하는 token을 복사합니다.

생성된 token은 아래와 같이 installer.py를 이용해 공유 secret `telegramapikey`로 저장합니다.

```text
python installer.py
```

<img width="766" height="27" alt="noname" src="https://github.com/user-attachments/assets/6ce85514-d637-40b1-a6ad-20932ea27a85" />

아래와 같이 python-telegram-bot을 설치합니다.

```text
pip install python-telegram-bot
```

Streamlit과 별개로 아래 명령어로 telegram bot을 준비합니다.

```text
python application/telegram_bot.py
```

이제 telegram에서 메시지를 보내면 동작을 확인할 수 있습니다. 또한, 아래 명령어를 telegram에서 활용할 수 있습니다. 

```text
/start - 안내 메시지
/model <모델명> - AI 모델 변경 (예: /model Claude 4.5 Sonnet)
/mcp - 현재 MCP 서버 목록 확인
```

이때의 결과는 아래와 같습니다. 

<img width="500" alt="image" src="https://github.com/user-attachments/assets/8d579ef4-f7d5-4938-a864-f5a3ae4ab41f" />

### Kiro-Cli 설치

Kiro-Cli를 이용하면 손쉽게 디버깅이나 설치와 같은 작업을 지원 받을 수 있습니다. EC2에 SSM으로 접속시 ec2-user로 전환합니다.

```text
sudo su - ec2-user
```

아래와 같이 설치합니다.

```text
curl -fsSL https://cli.kiro.dev/install | bash
```

아래 방식으로 인증을 할 수 있습니다.

```text
$ kiro-cli login --use-device-flow
✔ Select login method · Use for Free with Builder ID

Confirm the following code in the browser
Code: VNCC-PKNS

Open this URL: https://view.awsapps.com/start/#/device?user_code=VNCC-PKNS
Device authorized
Logged in successfully
```

아래와 같이 실행합니다. 모델 설정은 claude-opus-4.6, claude-sonnet-4.6, claude-opus-4.5, claude-sonnet-4.5, claude-sonnet-4, claude-haiku-4.5, deepseek-3.2, minimax-m2.1, qwen3-coder-next 와 같이 선택할 수 있습니다.

```python
kiro-cli chat --model claude-sonnet-4.6
```

## Chat UI로 실행

Flask 기반 [`chat_ui/`](./chat_ui/)가 정적 파일(`index.html`, `script.js`, `style.css`)과 API(`/api/chat`)를 함께 제공합니다. 백엔드는 **`application/langgraph_agent.run_langgraph_agent`** 로 Bedrock·MCP·Skills 에이전트를 실행합니다. **반드시 HTTP로 접속**해야 하며, `index.html`만 탐색기에서 `file://`로 여는 방식은 API 호출이 되지 않습니다.

1. **의존성 설치** (저장소 루트에서 가상환경을 쓰는 경우 활성화한 뒤)

   ```bash
   cd chat_ui
   pip install -r requirements.txt
   ```

2. **서버 기동**

   ```bash
   python app.py
   ```

   기본 포트는 **5001**입니다. 다른 포트를 쓰려면 예를 들어 `PORT=8080 python app.py`처럼 환경 변수 `PORT`를 지정합니다.

3. **브라우저에서 열기**

   터미널에 표시되는 주소(예: `http://127.0.0.1:5001`)로 접속합니다. 루트(`/`)에서 `index.html`이 서빙되므로 **`chat_ui/index.html` 파일을 직접 더블클릭하여 `file://`로 열 필요가 없습니다.**

   - 정상: `http://127.0.0.1:5001/` 또는 `http://localhost:5001/`
   - 비권장: `file:///.../chat_ui/index.html` (CORS·경로 문제로 `/api/chat`이 동작하지 않을 수 있음)

4. **포트를 바꾼 경우** (`file://`로 HTML만 열어야 하는 특수한 경우) 브라우저 쪽 API 주소를 맞추려면 `index.html`의 `<head>` 안에 다음과 같이 지정할 수 있습니다.

   ```html
   <meta name="chat-api-base" content="http://127.0.0.1:8080">
   ```

상세는 [chat_ui/README.md](./chat_ui/README.md)를 참조하세요.

### Context Window Management

긴 대화·거대 도구 결과(문서 fetch 등)를 처리하기 위하여 [runtime_agent/langgraph/langgraph_agent.py](./application/langgraph_agent.py)는 **두 계층**으로 컨텍스트를 관리합니다. 도구 출력 크기를 제한하고, 토큰이 임계치 이상이면 Codex처럼 compaction을 수행합니다. checkpointer·UI의 전체 대화는 유지하고, **모델에 넣는 입력만** 줄입니다.

```text
call_model 파이프라인
  sanitize (Bedrock용)
    → Tool Result Cap          # Codex: ~10k tok, head+tail
    → thinking sanitize
    → Codex Compaction         # 토큰 90% 임계치 + handoff 요약
    → system + messages → LLM
```

| 계층 | 역할 | 기준 |
|------|------|------|
| **Tool Result Cap** | 개별 도구 출력 크기 억제 | **~10k tokens**, head+tail middle truncate, **LLM 요약 없음** |
| **Conversation Compaction** | 대화가 길어질 때 오래된 구간을 handoff 요약으로 접기 | tokens (window의 90%), Codex local 스타일 |

#### Tool Result Cap (Codex local)

Compaction만으로는 **한 턴 안의 거대 `ToolMessage`**(예: `web_fetch`의 `get_raw_text`, MCP 조회 JSON)를 막지 못합니다. OpenAI Codex와 같이 **토큰 예산 + 가운데 truncate(head+tail)** 로 자릅니다. **LLM으로 도구 결과를 요약하지 않습니다.**

참고: [Codex truncate.rs](https://github.com/openai/codex/blob/main/codex-rs/utils/string/src/truncate.rs), 기본 `tool_output_token_limit` ≈ 10,000 tokens.

**기본값**

| 항목 | 상수 | 값 |
|------|------|-----|
| 도구 결과 1개 | `TOOL_RESULT_MAX_TOKENS` | **10,000** tokens |
| 토큰 추정 | `approx_tokens_from_text` | UTF-8 bytes / 4 |
| 자르기 | `truncate_middle_with_token_budget` | head 50% + tail 50%, 가운데 삭제 |
| 턴 합산 budget | (없음) | Codex와 같이 **결과마다 독립** cap |

**초과 시 형태**

```text
Warning: truncated tool output (original token count: N)
<head>…M tokens truncated…<tail>
```

마커/`Warning` 헤더는 retained text 예산 바깥에 붙습니다(Codex와 동일).

**삽입 위치**

1. **`_action_node`** — `ToolNode.ainvoke` 직후, state/checkpointer에 넣기 **전** (`_cap_tool_node_result`)
2. **`call_model`** — Bedrock용 메시지 정규화 후 `cap_tool_messages` 재적용 (옛 체크포인트 방어)

UI/SSE의 `truncate_for_stream`(약 8k)과 **별개**입니다. `tool_call_id`는 유지됩니다.

```python
# runtime_agent/langgraph/langgraph_agent.py
TOOL_RESULT_MAX_TOKENS = 10_000

def truncate_middle_with_token_budget(content, *, max_tokens=10_000) -> str: ...
def cap_tool_messages(messages, *, per_result_max_tokens=10_000) -> list: ...
def _cap_tool_node_result(result) -> dict: ...
```

단위 테스트: [runtime_agent/langgraph/test_tool_result_cap.py](./application/test_tool_result_cap.py)  
(head+tail 보존, 결과별 독립 cap, 요약 헬퍼 부재, 뒤 턴 본문 보존)

#### Conversation Compaction (Codex local)

OpenAI Codex **로컬** compaction을 LangGraph/`call_model`에 맞게 이식했습니다. 대화가 모델 context window의 **약 90%**에 이르면 오래된 구간을 handoff 요약으로 접고, 최근 사용자 발화와 **현재 턴**만 자세히 남깁니다.

참고 모델: [Codex Book — Compaction](https://xjli1972.github.io/the-codex-book-public/ch08-compaction.html), [codex compact.rs](https://github.com/openai/codex/blob/main/codex-rs/core/src/compact.rs)

**기본값**

| 항목 | 상수 | 값 |
|------|------|-----|
| 트리거 | `COMPACTION_TRIGGER_FRACTION` | context window의 **90%** |
| Hard cap | `COMPACTION_HARD_FRACTION` | **95%** (초과 시 retain user 예산 축소) |
| 최근 user 유지 | `COMPACTION_RETAIN_USER_TOKENS` | **20,000** tokens (newest-first) |
| 토큰 추정 | `approx_tokens_from_text` | UTF-8 bytes / 4 (Codex `APPROX_BYTES_PER_TOKEN`) |
| 요약 목표 | `COMPACTION_SUMMARY_TARGET_CHARS` | **8,000** chars |
| 기본 window | `COMPACTION_DEFAULT_CONTEXT_WINDOW` | **200,000** |

`get_model_context_window(model_id, model_type)`가 모델별로 window를 고릅니다. 예: Claude 1M급 ID → 1,000,000, OpenAI/GPT → 272,000, Nova/Ergo → 300,000, 그 외 → 200,000.

**State 필드** (모델 입력용 메타; UI 메시지 삭제 아님)

| 필드 | 의미 |
|------|------|
| `conversation_summary` | 지금까지 접힌 구간의 handoff 요약 텍스트 |
| `conversation_summary_through` | `messages`에서 이미 요약에 포함된 선두 인덱스 (증분 요약용) |

**모델 입력 레이아웃 (compaction 후)**

1. `[conversation summary]` — Codex식 checkpoint (Progress/Decisions, Constraints, Next steps, Critical data)
2. 최근 **HumanMessage**들 — ≤20k tokens, newest-first. 오래된 assistant/tool 본문은 verbatim으로 두지 않고 요약에 흡수
3. **마지막 HumanMessage → 끝까지** (`current_turn_tail`) — 해당 턴의 `AIMessage` / `ToolMessage` 쌍을 **그대로** 유지

3번은 Codex 원본(최근 user만 유지)과 다른 **필수 적응**입니다. Bedrock/LangGraph는 미해결 `tool_calls`↔`ToolMessage` 쌍이 필요하므로, 방금 받은 `use-context` 등 현재 턴 도구 결과를 요약만으로 대체하면 API 오류나 “본문을 못 봤다” 응답이 납니다.

**동작 단계**

1. `estimate_model_input_tokens` — 가능하면 최근 `AIMessage.usage_metadata`를 앵커로 쓰고, 그 이후 메시지만 bytes/4로 가산. 없으면 summary + uncovered tail을 bytes/4로 추정.
2. `tokens <= 90% * window` — 추가 compact 없이, 이미 요약이 있으면 `summary + retained users + tail` 뷰 유지.
3. 초과 시 — `conversation_summary_through`부터 **마지막 Human 직전**까지를 `summarize_conversation_segment`로 증분 요약.
4. `_retain_recent_user_messages` — 마지막 Human 이전의 실제 사용자 발화를 newest-first로 최대 20k tokens 복원.
5. `through`를 마지막 Human 인덱스로 갱신해 다음 호출에서 같은 구간을 재요약하지 않음.
6. 요약 실패 시 — 새 summary 없이 retained users + current-turn tail만 유지 (fallback).
7. 뷰가 95% hard cap을 넘으면 retain user 예산을 줄여 재구성.

```python
# runtime_agent/langgraph/langgraph_agent.py
COMPACTION_TRIGGER_FRACTION = 0.90
COMPACTION_HARD_FRACTION = 0.95
COMPACTION_RETAIN_USER_TOKENS = 20_000

def approx_tokens_from_text(text) -> int: ...
def get_model_context_window(model_id=None, model_type=None) -> int: ...
def estimate_model_input_tokens(messages, *, prior_summary="", prior_through=0) -> int: ...
def compact_messages_for_model(messages, *, prior_summary="", prior_through=0, context_window=...) -> tuple[list, str, int]: ...
def summarize_conversation_segment(messages, *, prior_summary="", target_chars=...) -> str | None: ...
```

단위 테스트: [runtime_agent/langgraph/test_conversation_compaction.py](./application/test_conversation_compaction.py)  
(트리거 미달 no-op, current-turn tool pair 보존, 증분 요약, fallback, retain user 예산, window 분기)

**Session Storage와의 관계**

- checkpointer(SQLite)에는 **전체 대화 이력**이 남습니다. Codex처럼 `replace_compacted_history`로 UI/롤아웃을 물리 교체하지 않습니다.
- compaction·cap은 LLM 컨텍스트 관리용이며, 화면 타임라인의 tool 결과 표시와는 별개입니다(SSE는 별도 truncate).

**CloudWatch 로그 키워드**

| 로그 | 의미 |
|------|------|
| `tool result truncated (codex middle):` | Tool Result Cap (head+tail) 적용 |
| `compacted conversation (codex-local):` | 대화 요약 성공 후 모델 뷰 재구성 |
| `compaction fallback without new summary (codex-local):` | 대화 요약 실패, users+tail만 유지 |

#### 두 계층의 관계 / 업계 대비

| 보호 | 무엇을 줄이는가 | 무엇을 못 막는가 |
|------|-----------------|------------------|
| Tool Result Cap (Codex middle) | **개별** tool 결과 크기 (~10k tok) | 오래된 대화 턴 자체 |
| Conversation Compaction | 오래된 **대화** (요약 + 최근 user) | 한 턴 안의 거대 tool 결과 |

**정상 구성 = Tool Result Cap + Codex Compaction.** 둘 다 `call_model` 경로에서 순서대로 동작합니다. 도구 결과에는 LLM 요약을 쓰지 않고, 대화가 길어질 때만 compaction 요약을 씁니다.

| | Codex (참고) | langgraph-skills (현재) |
|--|--------------|---------------------|
| 대화 압축 트리거 | window **90%** tokens | 동일 |
| 대화 압축 후 유지 | 최근 user ≤20k tok + summary | 동일 + **current-turn tail** (Bedrock용) |
| Tool 출력 | ~10k tok, **head+tail**, 요약 없음 | **동일** |
| History | compaction 시 세션 history 교체 가능 | checkpointer/UI **유지**, 모델 뷰만 압축 |

## 실행 결과

"contents/stock_prices.csv를 읽어서 그래프로 그리고 설명하세요."라고 입력후 결과를 확인합니다.

이어서 "결과를 Word 파일로 정리해주세요."라고 하면 (`docx` skill + Skill Mode 선택 시) Word 파일로 저장할 수 있습니다.

아래와 같이 SKILL 생성을 요청할 수 있습니다.

<img width="700" alt="image" src="https://github.com/user-attachments/assets/f12b214c-b7c2-407a-84b9-db9dae7fee77" />

skill-creator가 아래와 같이 tavily-search라는 skill을 생성합니다.

<img width="700" alt="image" src="https://github.com/user-attachments/assets/68c680a4-833a-4ab3-85b8-204cc1976106" />

아래와 같이 skill이 생성되었습니다.

<img width="700" alt="image" src="https://github.com/user-attachments/assets/bb0f3034-dea2-4716-a53a-c2916c17308d" />

이제 아래와 같이 tavily-search를 이용해 실행할 수 있습니다.

<img width="700" alt="image" src="https://github.com/user-attachments/assets/bf6e12b0-658a-4360-b30b-82e19a8a034a" />

## Reference

- [Agent Skills Specification](https://agentskills.io/specification)
- [anthropics/skills](https://github.com/anthropics/skills)
- [Agent Skills Home](https://agentskills.io/home)
- [Notion Skills for Claude](https://www.notion.so/notiondevs/Notion-Skills-for-Claude-28da4445d27180c7af1df7d8615723d0)
- [Claude Code Skills](https://support.claude.com/en/articles/12512176-what-are-skills)
- [Open Agent Skills](https://skills.sh/)
