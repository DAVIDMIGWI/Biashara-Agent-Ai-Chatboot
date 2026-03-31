# Biashara-Agent-Ai-Chatboot

Bilingual (English, Swahili) AI assistant for **Savanna Bites** (Nairobi): **Microsoft Foundry**, **AI Toolkit**, Flask web app, and MCP-backed menu/FAQs.

---

## Workshop

Build a bilingual (English, Swahili), AI assistant for Savanna Bites restaurant (Nairobi), using **Microsoft Foundry** and the **AI Toolkit** in VS Code.

## Start Here

1. Open [workshop/01-overview.md](workshop/01-overview.md) for prerequisites and session goals.
1. Follow the participant guide in [lab-guide.md](lab-guide.md).
1. Use [workshop/README.md](workshop/README.md) for section-by-section flow.

## Key Files

- [lab-guide.md](lab-guide.md): Participant index and sequence
- [workshop/](workshop/README.md): Split workshop sections
- [agent/system-prompt.md](agent/system-prompt.md): Agent instructions template
- [facilitator-notes.md](facilitator-notes.md): Trainer notes

## Workshop Flow

1. **Explore & Compare Models** — use GitHub Copilot Agent Mode and AI Toolkit Model Catalog
1. **Create Agent** — set up Biashara Agent in Agent Builder with `gpt-4.1-mini` via Microsoft Foundry
1. **System Prompt** — define the agent's personality, role, and language behaviour
1. **MCP Tools** — connect the local data server for grounded answers
1. **Evaluation** — run manual and AI-assisted evaluations on agent responses
1. **Web App** — deploy a Flask chat interface powered by the agent
1. **Export Code** — export agent code for production with Microsoft Agent Framework

## Getting Started

### Clone this repo

```bash
git clone https://github.com/DAVIDMIGWI/Biashara-Agent-Ai-Chatboot.git
cd Biashara-Agent-Ai-Chatboot
```

Open the folder in VS Code (or your editor):

```bash
code .
```

### Original workshop upstream

The material is based on the [Safaricom Decode Agents Workshop](https://github.com/BethanyJep/Safaricom-Decode-Agents-Workshop). To start from upstream instead, [fork it](https://github.com/BethanyJep/Safaricom-Decode-Agents-Workshop/fork) and clone your fork.

Then follow the workshop steps starting at [workshop/01-overview.md](workshop/01-overview.md).

## Additional Resources

1. [BRK441: Build and launch AI agents fast with Microsoft Foundry and the AI Toolkit](https://github.com/microsoft/aitour26-BRK441-Build-and-launch-AI-agents-fast-with-Microsoft-Foundry-and-the-AI-Toolkit)