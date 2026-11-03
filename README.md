# J.A.R.V.I.S.
### Just A Rather Very Intelligent System

**An Architecture-Driven, AI-Powered Desktop Automation Agent**

JARVIS is a modular desktop AI agent designed to understand natural-language instructions, reason about user intent, plan tasks, perceive the computer environment, and execute actions through specialized automation agents.

Unlike a conventional chatbot that only generates responses, JARVIS is designed around an agentic architecture that connects language-model reasoning with structured decision-making, task orchestration, screen perception, and real-world computer interaction.

The project focuses on building a reliable, extensible, and safety-conscious AI assistant with clear separation between intelligence, planning, decision-making, and execution.

---

## Overview

JARVIS aims to bridge the gap between conversational AI and practical desktop automation.

A user can provide a natural-language instruction. The system processes the instruction through its reasoning pipeline, determines the intended operation, resolves the required actions, creates an execution plan, and delegates the work to appropriate automation components.

### Core Capabilities

- **Agentic Reasoning:** Converts natural-language instructions into structured actions.
- **Intelligent Planning:** Validates, resolves, and organizes tasks before execution.
- **Modular Agent Architecture:** Separates reasoning, orchestration, and automation responsibilities.
- **Screen-Aware Perception:** Uses vision-language models to interpret visual information from the desktop.
- **Computer Automation:** Supports mouse and keyboard interaction through specialized agents.
- **Task Orchestration:** Supports coordinated execution, parallel processing, timeouts, and retry handling.
- **Safety Mechanisms:** Incorporates execution safeguards and an emergency-stop mechanism.
- **Local AI Integration:** Uses locally hosted language models for reasoning and planning.

---

## System Architecture

JARVIS follows a modular, multi-stage agent architecture. Each component has a defined responsibility, allowing individual modules to evolve without unnecessarily affecting the rest of the system.

### High-Level Architecture

```mermaid
flowchart TD
    U["User Instruction"] --> AB["Agent Brain"]
    AB --> V["Input Validation"]
    V --> I["Intent Interpretation"]
    I --> R["Action and Parameter Resolution"]
    R --> G["Execution Graph / DAG"]
    G --> P["Task Planner"]
    P --> DM["Decision Manager"]
    DM --> AO["Agent Orchestrator"]
    AO --> AD["Action Dispatcher"]
    AD --> TA["Tool / Automation Agents"]
    TA --> OS["Desktop Environment"]
    OS --> O["Execution Results"]
    O --> AO
    AO --> AB
    AB --> RESP["Final Response"]

    SA["Screen-Aware Perception"] --> AB
    SA --> TA

    ES["Emergency Stop"] -.-> AO
    ES -.-> AD
```

### Execution Pipeline

**1. Agent Brain**

The central reasoning component responsible for interpreting user instructions and coordinating the agent workflow.

Responsibilities:
- Understand user intent.
- Validate the generated plan.
- Resolve actions, parameters, and tools.
- Construct structured execution instructions.

**2. Decision Engine**

Determines how the system should proceed after interpreting an instruction.

Responsibilities:
- Evaluate the proposed actions.
- Determine execution requirements.
- Handle decision-making and execution state.
- Coordinate planning and dispatch.

**3. Planning and Execution Graph**

Converts resolved operations into an organized execution structure.

Responsibilities:
- Represent task dependencies.
- Organize execution sequences.
- Support multi-step workflows.
- Enable coordinated execution.

**4. Agent Orchestrator**

Coordinates the execution lifecycle.

Responsibilities:
- Manage agent execution.
- Coordinate parallel tasks.
- Handle execution timeouts.
- Manage retry policies.
- Track execution outcomes.

**5. Action Dispatcher**

Acts as the bridge between the orchestration layer and automation components.

It supports the specialized agent-dispatching workflow as well as the legacy action-registry execution path.

**6. Automation Agents**

Specialized components responsible for interacting with the desktop environment.

Examples include:
- Screen-aware automation.
- Mouse automation.
- Keyboard and input automation.

---

## Screen-Aware AI Perception

JARVIS incorporates a dedicated screen-perception component to make desktop automation more context-aware.

Instead of relying exclusively on predefined coordinates or hardcoded instructions, the perception subsystem is designed to interpret visual information and help the agent understand the current screen.

### Vision Pipeline

```mermaid
flowchart LR
    A["Desktop Screenshot"] --> B["Image Preprocessing"]
    B --> C["Vision-Language Model"]
    C --> D["Visual Understanding"]
    D --> E["Target Localization"]
    E --> F["Automation Agent"]
    F --> G["Desktop Interaction"]
```

### Technology

- Qwen2-VL-2B-Instruct
- PyTorch
- Transformers
- CUDA acceleration
- EasyOCR
- Pillow

The vision subsystem is designed to support screen observation, visual understanding, and target localization.

---

## Intelligent Agent Orchestration

A key design objective of JARVIS is to separate deciding what should happen from actually performing an action.

The orchestration architecture provides a structured execution flow.

### Design Principles

| Component | Responsibility |
|---|---|
| Agent Brain | Understand and interpret instructions |
| Validator | Validate structured agent output |
| Resolver | Resolve actions, tools and parameters |
| Planner | Organize tasks and dependencies |
| Decision Manager | Coordinate execution decisions |
| State Manager | Manage execution state |
| Agent Orchestrator | Coordinate agents |
| Action Dispatcher | Route operations to executors |
| Automation Agents | Perform desktop interactions |

The architecture also retains a legacy ActionRegistry execution path alongside the newer agent-dispatching approach.

---

## Safety and Reliability

Desktop automation requires more than successful action execution. It must also provide mechanisms to prevent unwanted or uncontrolled interactions.

JARVIS incorporates safety-oriented design decisions.

### Emergency Kill Switch

JARVIS includes an emergency-stop mechanism with the keyboard shortcut:

**`Ctrl + Alt + F12`**

The emergency-stop component is designed around:
- Thread-safe stop-state handling.
- A latched emergency-stop state.
- Explicit stop-state checks.
- Listener lifecycle management.
- Execution safeguards within the automation architecture.

### Execution Reliability

Additional architectural mechanisms include:

- Configurable execution timeouts.
- Retry controls.
- Parallel task coordination.
- Execution-state management.
- Controlled failure handling.

The emergency stop is intended to stop JARVIS-managed execution cooperatively. It should not be interpreted as a guarantee that every external process or operating-system action can be terminated immediately.

---

## Technology Stack

| Category | Technologies |
|---|---|
| Primary Language | Python |
| AI / LLM | Ollama, Mistral |
| Vision-Language Model | Qwen2-VL-2B-Instruct |
| Deep Learning | PyTorch |
| Model Integration | Hugging Face Transformers |
| OCR | EasyOCR |
| Image Processing | NumPy, Pillow |
| Data Validation | Pydantic |
| Desktop Automation | pynput |
| Environment Management | uv |
| Version Control | Git, GitHub |
| Hardware Acceleration | CUDA |

---

## Project Structure

The repository is organized around the agent engine and its screen-perception subsystem.

```text
JARVIS/
│
├── agent_engine/
│   ├── agent_brain/
│   ├── decision_engine/
│   ├── planning/
│   ├── orchestration/
│   └── dispatcher/
│
├── screen-aware-model/
│   ├── model/
│   ├── perception/
│   └── localization/
│
├── pyproject.toml
├── uv.lock
└── README.md
```

The directory names above illustrate the logical architecture; consult the actual source tree for the exact module and file names.

---

## Installation and Setup

### Prerequisites

- Windows 10/11 recommended.
- Python 3.13 or newer.
- Git.
- uv package manager.
- CUDA-compatible GPU recommended for accelerated vision inference.
- Ollama and the configured local language model for local LLM functionality.

### 1. Clone the repository

```bash
git clone https://github.com/lakshay-manocha/JARVIS.git

cd JARVIS
```

### 2. Create a virtual environment

```bash
uv venv
```

### 3. Activate the environment

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```bash
uv sync
```

### 5. Configure local AI models

Install and configure the required local models and model dependencies according to their respective documentation.

Ollama: https://ollama.com/

Hugging Face: https://huggingface.co/

**Note:** The exact application launch command and model configuration should be taken from the current executable entry point and configuration files in the repository.

---

## Development Philosophy

JARVIS is being developed around the following engineering principles:

1. **Modularity:** Keep reasoning, planning, orchestration, and execution independently maintainable.
2. **Separation of Concerns:** Avoid mixing AI decision-making with low-level desktop operations.
3. **Extensibility:** Make it possible to introduce additional agents and tools.
4. **Reliability:** Incorporate controlled execution, state handling, and failure management.
5. **Safety First:** Provide emergency-stop functionality and execution safeguards.
6. **Local-First AI:** Explore locally hosted models for greater control over inference and data.

---

## Current Development Focus

JARVIS is an evolving engineering project focused on improving the reliability and intelligence of autonomous desktop agents.

Key areas of development include:

- Strengthening the agent reasoning and decision-making pipeline.
- Improving structured planning and task execution.
- Integrating screen-aware perception with desktop automation.
- Refining orchestration and execution-state management.
- Improving emergency-stop integration across execution boundaries.
- Expanding testing and reliability validation.

---

## Future Roadmap

| Area | Planned Direction |
|---|---|
| Agent Intelligence | Improved intent understanding and reasoning |
| Visual Perception | More reliable visual target recognition |
| Automation | Expanded desktop and application interactions |
| Orchestration | More robust multi-agent coordination |
| Safety | Stronger cancellation and execution controls |
| Memory | Improved contextual and persistent memory |
| Testing | Broader integration and regression coverage |
| Performance | Optimized local inference and GPU utilization |

---

## Contributing

Contributions, suggestions, and technical feedback are welcome.

1. Fork the repository.
2. Create a feature branch.
3. Implement your changes.
4. Test the changes.
5. Submit a pull request describing the implementation.

Please keep changes modular and preserve the separation between reasoning, planning, orchestration, and execution.

---

## Author

**Lakshay Manocha**

Computer Science Engineering | AI & Machine Learning | Agentic AI | Software Engineering

- GitHub: https://github.com/lakshay-manocha
- Project: https://github.com/lakshay-manocha/JARVIS

---

## License

Refer to the repository for the applicable license.

---

*JARVIS — Moving beyond conversational AI towards intelligent, perception-driven desktop automation.*
