# AI Agent Memory Architectures and JSON/jq/TOON-Based Designs

## Executive Summary

Modern AI agents depend on explicit memory architectures to overcome finite context windows and behave as persistent, stateful systems rather than stateless chatbots. Most production systems converge on a layered design combining short‑term context, episodic logs, semantic knowledge, and structured state, often backed by vector stores and databases. Recently, state‑centric designs that store agent memory as structured objects (often JSON) and inject only relevant slices into the context have gained traction as a more reliable alternative to pure retrieval‑based memory.[^1][^2][^3][^4][^5]

At the same time, two practical pressures—controlling memory growth and reducing token usage—are pushing designers toward compact formats and more expressive query layers. jq has emerged as a de‑facto DSL for robust JSON querying in LLM workflows, while TOON (Token‑Oriented Object Notation) offers a token‑efficient encoding of the JSON data model aimed specifically at LLM prompts and agent‑to‑agent communication. There are already systems that: (1) store large JSON objects server‑side and expose jq queries to the model, and (2) swap JSON for TOON in agent memory/state payloads to cut token usage by 30–60%. However, there does not yet appear to be a widely adopted, framework‑agnostic, "drop‑in" JSON memory layer that standardizes jq as the primary query interface while using TOON as the default on‑wire representation.[^6][^7][^8][^9][^10]

This creates a clear opportunity: a memory subsystem that treats state as typed JSON/TOON objects, exposes a jq‑based query API to agents and tools, and integrates with vector search for semantic recall. Such a design fits well with emerging best practices around state‑based memory, offers strong observability, and can be slotted under multiple agent frameworks as long as they can call tools or HTTP endpoints.

## 1. Conceptual Models of AI Agent Memory

### 1.1 Tripartite and human‑inspired memory models

A growing body of practitioner and academic work converges on a human‑inspired decomposition of agent memory into short‑term (working) memory, episodic memory, and semantic/procedural memory. Short‑term memory corresponds to the current context window (recent turns, instructions, retrieved documents) and is limited by the model’s maximum token length. Episodic memory captures time‑stamped experiences—interactions, tool calls, episodes of environment interaction—while semantic memory encodes durable facts, user preferences, and generalized knowledge derived from those experiences.[^3][^4][^11][^12][^1]

This tripartite model is used in multiple recent overviews of "long‑term LLM agents", which emphasize that unbounded external memory is necessary for agents to learn from history, maintain identity, and plan over extended horizons. Position papers from the research community further argue that episodic memory—with properties like single‑shot encoding of specific events, time‑stamps, and contextual cues—is a missing ingredient for truly long‑term agents.[^4][^12]

### 1.2 State‑based vs retrieval‑based memory

Two broad paradigms dominate production designs: retrieval‑based memory and state‑based (or profile/state object) memory. Retrieval‑based memory treats past interactions as documents in a corpus queried via semantic search; this is the classic vector‑database‑backed RAG pattern applied to conversations and logs. In contrast, state‑based memory encodes the agent’s knowledge about the world and the user into structured fields (e.g., `user.profile`, `global_memory.notes`), with clear precedence rules and update semantics.[^5]

OpenAI’s Agents SDK exemplifies the state‑based approach: the agent maintains a structured `state` object containing a `profile` and curated long‑term `global_memory.notes`, each with timestamps and keywords to support decay and consolidation. The design explicitly positions state‑based memory as more reliable than pure retrieval, since it supports belief updates, conflict resolution by recency, and deterministic decision‑making without relying solely on semantic search hits. In practice, many robust systems combine the two: structured state for authoritative facts and preferences, plus episodic/semi‑structured logs searchable via embeddings.[^5]

## 2. Common Memory Architectures and Patterns

### 2.1 Short‑term buffers and summarization

Most frameworks start with short‑term memory implemented as a conversation buffer or sliding window over recent turns. LangChain, for example, exposes multiple buffer variants: full conversation history, last‑K messages, token‑bounded buffers, and automatic summarization memories that periodically condense older context into a shorter summary. These patterns trade off fidelity vs context size: buffer memories preserve exact detail but grow unbounded, while summary memories lose fine‑grained information but remain stable in length.[^13][^14]

Conversation summary buffers in LangChain maintain a rolling context by combining a recent window of raw messages with an LLM‑generated summary of earlier parts of the conversation. Token‑based buffers instead flush old turns when a configurable token budget is exceeded, providing more predictable interaction with varying message lengths. These primitives are typically used as the immediate context fed to the model, separate from long‑term stores.[^13]

### 2.2 Episodic logs and vector‑store memory

Episodic memory is commonly implemented as logs of interactions, tool calls, environment states, and outcomes, stored in databases or object stores with metadata such as timestamps, tags, user IDs, and task identifiers. Several architectural guides describe workflows where each turn or action is appended as a structured record, then periodically embedded into a vector store for semantic retrieval.[^15][^16][^3][^4]

These episodic stores are queried at the start of a new task or conversation: the current context (e.g., user request, environment state) is embedded, and the top‑K most similar past episodes are retrieved and injected into the prompt as "memories". Vendors such as Databricks emphasize using vector databases (or Lakehouse‑integrated vector search) to support episodic and semantic recall over large memory corpora, particularly when the memory includes both structured and unstructured content.[^16][^3][^15]

### 2.3 Long‑term semantic and factual memory

Beyond episodic logs, many designs promote durable facts and user preferences into long‑term semantic memory. Articles on agent memory distinguish between user‑specific factual memory (preferences, profile, ongoing objectives) and environment‑specific factual memory (shared world state, external system snapshots). This long‑term factual memory is often used to ensure consistency, personalization, and grounding across sessions, complementing the more transient contents of short‑term buffers.[^2][^4]

In state‑centric designs like the OpenAI Agents SDK, semantic memory is encoded directly as structured fields or curated notes under a user’s state object, with explicit policies for when to promote temporary observations into durable global memory. In more RAG‑centric systems, factual knowledge is instead stored as documents in a vector store or knowledge graph and retrieved when relevant, using summarization and entity extraction pipelines to convert episodic logs into reusable knowledge.[^3][^15][^5]

### 2.4 Procedural and skill memory

Some architectures add a procedural or skill memory layer, representing reusable workflows, policies, and tool‑usage patterns that the agent has learned over time. In practice this often manifests as templates, graphs (e.g., LangGraph), or toolchains stored outside the model and invoked based on high‑level intent, rather than explicit sequence memories. However, logs of successful procedurally complex episodes can be tagged and used as retrieval examples, blurring the line between episodic and procedural memory.[^8][^1][^3]

### 2.5 Multi‑tier memory and OS‑like designs

MemGPT proposes an OS‑inspired multi‑tier memory architecture that distinguishes between an LLM’s main context (analogous to RAM) and external context (analogous to disk), with explicit "interrupts" where the model decides what to swap in or out. In MemGPT, the system messages teach the model to treat its external memory as a resource it can read and write, enabling effectively unbounded context by storing most information outside the immediate prompt.[^17]

Other architectural write‑ups for long‑term agents similarly describe tiered memory systems: short‑term buffers for immediate reasoning, episodic stores for recent history, and permanent or slow memory for long‑lived facts and summaries. The key challenge is designing the control logic—often partially delegated to the model itself—for when to write, promote, summarize, and recall across tiers.[^4][^3]

## 3. Representative Frameworks and Platform Implementations

### 3.1 LangChain memory modules

LangChain provides a broad set of memory classes that can be composed, including:

- Conversation buffers (full, windowed, token‑bounded)
- Conversation summarization memories
- Entity memory and knowledge‑graph‑backed memories
- Vector‑store‑backed memory that retrieves salient past snippets on each call[^14][^13]

These classes encapsulate different strategies for managing chat history and retrieved context, and can be attached to chains or agents with minimal code. They mainly address short‑term and conversational memory, often delegating longer‑term persistence to external stores like vector databases or custom backends.[^13]

### 3.2 Databricks / Mosaic AI stateful agents

Databricks’ Mosaic AI Agent Framework introduces explicit support for stateful agents with short‑term and long‑term memory concepts. Short‑term memory is handled via thread‑scoped state and checkpointing, enabling replay and debugging of agent trajectories, while long‑term memory stores key insights across sessions, often in Lakehouse tables and vector indices.[^11][^18]

Lakebase, a managed OLTP engine integrated into the Databricks Lakehouse, is presented as a durable memory store for production agents, supporting both transactional state and analytical queries over agent histories. Guidance from Databricks and partners describes architectures where agent memory spans short‑term buffers, Lakehouse tables for long‑term factual and episodic data, and vector search for semantic retrieval over those tables.[^18][^16]

### 3.3 OpenAI ChatGPT and Agents memory

OpenAI’s ChatGPT has rolled out a persistent memory feature that lets the assistant retain information about the user across conversations, with user‑level controls for what is remembered and how it is used. Documentation emphasizes that the system stores specific details as "saved memories" and also derives insights from chat history, then uses this combined memory to provide more tailored responses.[^19][^20]

The OpenAI Agents SDK extends this idea in a programmable way: developers maintain a structured state object containing a user profile and global and session memory notes, which are injected into the prompt via context‑engineering utilities. The SDK advocates explicit policies for precedence and conflict resolution (e.g., latest message overrides memory; session overrides global), pushing developers toward clean, deterministic state management rather than ad‑hoc retrieval alone.[^5]

### 3.4 MemGPT and OS‑style memory control

MemGPT, framed as moving "towards LLMs as operating systems", teaches the model to manage its own multi‑level memory by deciding what to store in main context vs external storage and when to trigger interrupts to page data in or out. The implementation separates main context (what is in the prompt) from external context stored in a database or file system, and uses system prompts to give the model explicit APIs for reading and writing to external memory.[^17]

Experiments in domains like conversation and document analysis demonstrate that this OS‑inspired design can achieve effectively unbounded context while respecting the model’s finite context window, at the cost of more complex prompt engineering and tooling.[^17]

### 3.5 Independent agent memory libraries and patterns

Independent write‑ups and open‑source projects describe persistent memory systems that combine manual notes, inferred patterns, and conversation logs into integrated memory graphs. These systems typically expose search APIs that return related memories based on both text search and graph connectivity, then inject the retrieved context into prompts as needed.[^21]

Blog posts and tutorials on "memory patterns for AI agents" further codify patterns such as separate stores for short‑term, long‑term, and episodic memory, with guidance on when to use each and how to decide what to store. Many of these patterns can be implemented on top of generic databases, vector stores, and file‑based logs, reinforcing the idea that agent memory is an architectural concern rather than a single technology choice.[^22]

## 4. Data Representations and Query Layers for Memory

### 4.1 JSON as the de‑facto structured memory format

JSON remains the dominant representation for structured state, tool outputs, and memory objects in LLM and agent systems, due to its ubiquity in APIs, logs, and configuration, as well as strong ecosystem support. Many platforms and frameworks represent agent state, conversation events, and memory entries as JSON documents or rows with JSON payloads, sometimes layered on top of relational storage.[^23][^24]

JSON’s strengths are interoperability and readability, but in LLM workflows, it becomes token‑heavy when large objects are injected into prompts, since every brace, quote, and repeated key consumes tokens. This has led practitioners to seek formats and patterns that preserve JSON’s semantics while reducing on‑wire verbosity for model interactions.[^6][^8]

### 4.2 jq as a robust JSON query DSL

jq is a Turing‑complete, declarative language and command‑line utility for parsing, filtering, and transforming JSON data, widely used in DevOps, logs processing, and API integrations. Its concise syntax allows complex extractions and transformations (maps, filters, reductions, streaming) to be expressed in short programs that are easy to sandbox and run deterministically.[^24][^23]

Within LLM/agent workflows, several patterns have emerged that use jq as the primary query or transform layer over large JSON payloads. Arize AI’s Alyx system, for example, introduces a "LargeJSON" abstraction where tools can return arbitrarily large JSON traces; instead of sending these into the model, the system stores them server‑side and lets the agent carry a `json_id` plus a small preview. The agent then uses jq (and grep) to fetch targeted slices of the JSON when needed, shifting from "hold everything" to "know how to retrieve" and dramatically reducing context pressure.[^9]

Other tools, such as Jaiqu, llm‑jq, and jq MCP servers, use LLMs to generate jq programs from natural language prompts, then execute those programs against JSON data. Jaiqu, for instance, is described as an AI agent that creates repeatable jq transformation queries to map input JSON into arbitrary output schemas, including schema validation and fuzzy key matching. Community tools like `llm-jq` integrate jq into local LLM CLIs so users can describe desired transformations in natural language and have the model emit jq filters, which are then run as separate deterministic processes.[^25][^26][^27]

These patterns highlight jq’s suitability as a safe, composable query and transform DSL for large JSON memories: jq runs outside the model, results are deterministic and testable, and the model only needs to decide what jq queries to request rather than directly operating over raw JSON.

### 4.3 JSON + jq in agent memory workflows

Architectures like Arize’s LargeJSON already implement a pattern that is close to a JSON+jq memory layer: large JSON structures (e.g., traces, spans) are stored server‑side, and agents receive a lightweight handle plus a preview, then issue jq queries to retrieve relevant slices as needed. This decouples storage from context and allows memory to grow without linearly increasing token usage.[^9]

jq MCP servers, designed for frameworks like Claude’s Model Context Protocol, similarly provide tools that query huge JSON files with jq and return only the filtered results to the model. This effectively turns JSON corpora into queryable memory pools where the model can retrieve structured snippets on demand, constrained by the jq interface. However, these tools are typically generic JSON query utilities, not full opinionated agent memory frameworks with schemas for episodic, semantic, and state‑based memory.[^27]

Combined with structured state approaches like OpenAI’s `state` objects, JSON+jq can serve as a flexible internal representation and query layer: state and memories are stored as JSON, and jq is used to express filters such as "all memories for user X tagged `payment_issue` since last week" or "extract the current state slice relevant to shipping preferences". This aligns closely with the idea of a JSON‑based, jq‑queried drop‑in memory system.[^23][^5]

## 5. TOON and Token‑Efficient Structured Context

### 5.1 TOON: Token‑Oriented Object Notation

TOON (Token‑Oriented Object Notation) is a compact, human‑readable format that encodes the JSON data model (objects, arrays, primitives) while minimizing tokens in LLM interactions. It borrows from YAML’s indentation for nesting and from CSV/tabular formats for uniform objects, removing most punctuation like braces, quotes, and colons while preserving deterministic, lossless round‑trips to and from JSON.[^7][^8]

Benchmarks from the TOON project and independent articles report token reductions of roughly 30–60% compared to pretty‑printed JSON and around 20–25% compared to compact JSON, while maintaining or slightly improving model accuracy on mixed‑structure tasks. TOON thus targets the exact pain point of structured payloads in prompts: verbose syntax that adds no semantic value for the model but inflates cost and latency.[^28][^7][^6]

### 5.2 TOON for agent memory, RAG, and multi‑agent systems

Practitioner write‑ups explicitly position TOON as a better format than JSON for:

- Agent memory payloads
- RAG chunks and citations
- Tool outputs and telemetry logs
- Multi‑agent chat messages and planning traces[^10][^29][^6]

Case studies report that simply swapping JSON for TOON in agent‑to‑agent payloads allows much longer workflows before hitting context limits—e.g., increasing from three to six steps in a multi‑agent system and reducing token usage by around 47% for internal hand‑offs, with no changes to business logic. Vendor and consultancy blogs highlight use cases like storing agent memory, logging tool actions, and passing structured messages between agents as ideal domains where TOON’s savings accumulate quickly.[^29][^10][^6]

LinkedIn discussions and blog posts from AI infrastructure teams report that switching agent memory and intermediate state payloads from JSON to TOON led to 30–60% token savings in real workloads, while JSON remains preferred for APIs, deep nesting, and persistence. A Microsoft agent‑framework GitHub discussion explicitly explores optional TOON support for token‑efficient structured context (tool outputs, RAG results, memory/state), indicating platform‑level interest though not yet standardization.[^30][^29][^6]

### 5.3 Limitations and trade‑offs of TOON

TOON’s authors and practitioners note limitations: it is optimized for uniform complex objects and shallow to moderate nesting, and it is not intended as a general‑purpose storage or API payload format. Deeply nested structures can erode token savings, and TOON lacks intrinsic schema definition facilities (developers typically reuse JSON Schema for validation and tooling).[^7][^28][^6]

As a result, recommended practice is to treat TOON as a prompt‑time or on‑wire representation and keep JSON (or relational/columnar formats) as the canonical storage format for memory and state. For a memory system, this suggests storing data as JSON (or JSON columns in a database) while converting selected slices into TOON when injecting them into the model’s context.[^6][^7]

## 6. Survey of Related Implementations vs the Proposed Design

### 6.1 Elements of the proposed idea

The proposed design can be decomposed into:

1. A JSON‑based, pluggable memory layer that stores agent state and memories as structured objects.
2. jq as the primary query DSL for filtering, aggregating, and transforming memory.
3. Optional TOON encoding of memory slices when sending them into the model, to improve token efficiency.
4. A drop‑in integration surface (e.g., HTTP API, MCP server, or framework‑specific adapter) so agent frameworks can adopt it without major changes.

The survey below compares existing systems along these axes.

### 6.2 Systems using JSON + jq for large memory objects

Arize AI’s LargeJSON abstraction stores very large JSON traces and spans server‑side and exposes a simple querying layer composed of jq for structured querying and grep for regex search. Agents pass around a `json_id` and a preview rather than the full JSON, then issue jq queries to retrieve targeted slices only when needed, explicitly addressing context pressure and retrieval precision.[^9]

jq MCP servers (e.g., Berry Dev’s jq MCP Server for Claude Desktop) similarly allow AI agents to query huge JSON files via jq through tools that accept a JSON file handle and a jq filter, returning only the filtered results. Community tooling like `llm-jq` and blogs on "AI‑supported JSON extraction" show a pattern of using LLMs to generate jq programs, but they remain generic query tools over arbitrary JSON rather than opinionated memory backends.[^26][^25][^27]

These systems demonstrate that JSON+jq as a querying interface for large, agent‑adjacent data is already in practical use, but they stop short of defining a complete memory architecture with schemas for episodic, semantic, and state‑based memory, promotion rules, and decay.

### 6.3 Systems using JSON/state objects as agent memory

The OpenAI Agents SDK and ChatGPT memory feature embody a state‑based memory design where a typed `state` object encodes user profiles and long‑term notes, serialized and stored outside the model. The SDK provides context‑injection utilities and memory policies but does not prescribe a particular query language; developers typically interact with the state via regular code or framework APIs rather than jq.[^19][^5]

Databricks’ stateful agent patterns with Lakebase similarly treat memory as structured tables and thread‑scoped state objects, with SQL, vector search, and framework APIs as the primary query mechanisms. Tutorials on agent memory architectures recommend using relational and vector stores for long‑term memory, with application code handling queries and updates; again, jq is not the primary interface.[^11][^15][^16][^18][^3]

In effect, these systems realize the "JSON/state‑based memory" half of the proposed design but not the jq query‑interface half.

### 6.4 Systems adopting TOON for structured agent payloads

Multiple blogs and repositories document using TOON specifically for LLM applications, including agent memory, RAG chunks, and tool outputs. Practitioners describe converting JSON agent payloads (intermediate state, memory entries, logs) into TOON before sending them to the model, achieving substantial token savings and enabling longer workflows before hitting context limits.[^8][^10][^29][^6]

Official TOON repositories and articles position it as "JSON reimagined for LLMs", providing libraries in multiple languages (e.g., Python, .NET) for converting between JSON and TOON so that existing systems can adopt it with minimal changes. Some framework maintainers (e.g., Microsoft’s agent framework discussion) are considering optional TOON support for structured context such as tool outputs and memory/state, but these are early explorations rather than standardized features.[^30][^7]

Therefore, TOON is already used as a token‑efficient on‑wire format for agent memory and state in bespoke systems, but there is no widely adopted, framework‑agnostic memory component that combines TOON with jq and a canonical JSON schema.

### 6.5 Combined JSON + jq + TOON memory systems

Across the surveyed sources, no off‑the‑shelf system was found that:

- Defines a standard JSON schema for agent memory (short‑term, episodic, semantic, state) and
- Exposes jq as the primary query interface for both human operators and LLM tools and
- Uses TOON by default for serializing retrieved memory slices into prompts.

There are systems combining two of the three components: LargeJSON and jq MCP servers (JSON + jq), and various TOON‑based agent payload designs (JSON + TOON), but not a single, integrated, language‑neutral memory backend that is explicitly marketed as a "drop‑in" solution.[^27][^29][^7][^30][^5][^9]

Given the rapid pace of ecosystem development, smaller or unpublished projects may exist, but within accessible public sources as of early 2026, the exact combination proposed remains unstandardized.

## 7. Design Implications and Recommendations for a JSON/jq/TOON Memory Layer

### 7.1 Aligning with best‑practice memory architectures

A JSON/jq/TOON memory system can align with the tripartite and multi‑tier architectures by modeling:

- Short‑term memory: recent turns, working variables, and temporary tool results, often kept in process and summarized into longer‑term stores when needed.[^1][^13]
- Episodic memory: append‑only time‑stamped records of interactions, decisions, and outcomes, stored as JSON rows with metadata and optionally embedded into a vector index.[^15][^3]
- Semantic/state memory: curated JSON objects representing user profiles, environment state, and durable facts, with explicit update and precedence rules similar to OpenAI’s `profile` and `global_memory.notes`.[^2][^5]

This pattern allows the memory layer to be opinionated about structure (schemas, indices) while still serving generic JSON to calling agents and tools.

### 7.2 jq as the memory query interface

Using jq as the query interface offers several advantages:

- Expressive, declarative filters that can select, transform, and aggregate memory entries in one step.
- Deterministic, sandboxable execution, which is important for security when queries are influenced by model outputs.[^24][^23]
- Composability with existing DevOps tooling and streaming/pipe‑based processing, enabling reuse of the same memory store in offline analytics and debugging.[^24]

In practice, the memory layer could expose:

- A low‑level API that accepts a jq filter and returns the resulting JSON/TOON slice.
- Higher‑level helpers (or separate tools) for common patterns such as "fetch recent episodic memories matching tags X" or "get current user state", which internally compile to jq.

To handle semantic queries ("find previous times we debugged a similar issue"), the system would still need an embedding‑backed index that maps from text queries to candidate JSON records, after which jq can refine or project the data.

### 7.3 TOON for token‑efficient context injection

In line with current recommendations, JSON can remain the canonical storage format, while TOON is used only when serializing memory slices into the model’s context. The memory layer would:[^7][^6]

1. Execute jq over stored JSON to produce a minimal result set.
2. Optionally post‑process or summarize the result via LLM tools.
3. Convert the final JSON into TOON before injecting it into the prompt.

This design captures the documented benefits of TOON—30–60% token savings and improved prompt clarity—without forcing tooling changes in the storage layer. It also keeps open the option of alternative encodings in the future, since TOON is a reversible view over JSON.[^28][^29][^6]

### 7.4 Integration points with existing frameworks

To be truly "drop‑in", the memory layer should present interfaces that match existing framework expectations:

- HTTP/JSON APIs callable as tools (OpenAI Agents, Claude MCP, etc.).
- SDKs or adapters for popular frameworks such as LangChain, LlamaIndex, and Microsoft’s agent framework.
- A schema‑aware configuration format describing memory tables/collections, indices, and jq query templates.

Given that multiple ecosystems already have jq‑based tools (e.g., jq MCP servers) and TOON conversion libraries in Python and .NET, the primary engineering work is to define robust schemas and opinionated workflows (promotion, summarization, decay) on top of those primitives rather than invent the primitives themselves.[^25][^27][^30][^7]

### 7.5 Risks and open questions

Key risks and open questions for such a system include:

- **Complex jq filters as model outputs**: generating jq from LLMs can be brittle; existing tools use retry and validation loops (as in Jaiqu) to ensure valid filters.[^25]
- **Performance on very large memories**: jq operates on JSON streams and files but may require careful sharding and indexing for multi‑tenant, high‑volume agent memory stores.[^23]
- **Semantic vs structural querying**: jq is structural; semantic retrieval still needs embeddings and vector search, which must be integrated cleanly.
- **Evolving schemas**: as agents gain new capabilities, memory schemas may need migration mechanisms, versioning, and backward compatibility logic.

Despite these challenges, the survey suggests that the ecosystem has already validated each building block—JSON/state‑based memory, jq‑mediated querying, and TOON for token‑efficient structured context—leaving significant room for a cohesive, standards‑driven implementation that combines them.

## 8. Conclusion

The current state of practice in AI agent memory design emphasizes layered architectures (short‑term, episodic, semantic), structured state objects for reliable personalization, and vector‑augmented stores for semantic recall. Frameworks like LangChain, Databricks Mosaic AI, MemGPT, and OpenAI’s Agents SDK demonstrate different points in this design space but share the core idea that external memory is essential for long‑horizon, stateful behavior.[^1][^3][^11][^5][^13][^17]

Parallel to this, there is clear momentum toward more efficient representations and query layers for structured agent state: jq has emerged as a robust JSON DSL for querying large data objects without flooding the context window, while TOON provides a token‑efficient encoding of the JSON data model tailored to LLM prompts. Several systems already use JSON+jq as a retrieval layer or TOON as a prompt format for agent memory and internal payloads, but an integrated, framework‑agnostic JSON/jq/TOON memory component has not yet crystallized in public open‑source or major platforms.[^8][^27][^30][^7][^9][^25]

For a new design, this landscape is favorable: it confirms demand, validates the individual primitives, and leaves a gap for a cleanly designed, opinionated memory layer that makes state explicit, queryable via jq, and token‑efficient via TOON. Such a system, if built with strong schemas, indices, and integration adapters, could serve as a drop‑in backbone for a wide variety of AI agents and multi‑agent systems.

---

## References

1. [The 3 Types of Long-term Memory AI Agents Need](https://machinelearningmastery.com/beyond-short-term-memory-the-3-types-of-long-term-memory-ai-agents-need/) - Discover the three types of long-term memory that transform AI agents from simple chatbots into auto...

2. [Different Types of Memory | Towards AI](https://towardsai.net/p/l/different-types-of-memory) - Author(s): Sai Teja Gangapuram Originally published on Towards AI. LangChain DeepDive — Memory U+007...

3. [MemGPT: Towards LLMs as Operating Systems](https://arxiv.org/pdf/2310.08560v1.pdf)

4. [Three Types of AI Agent Memory](https://cobusgreyling.substack.com/p/three-types-of-ai-agent-memory) - Three Types of AI Agent Memory ; At a long-term level, factual memory splits into user-specific and ...

5. [Step 3 -- Writing The...](https://betterstack.com/community/guides/ai/toon-explained/) - A practical guide to using TOON (Token-Oriented Object Notation) to reduce token usage in LLM workfl...

6. [GitHub - AgentOps-AI/Jaiqu: Automatically reformat any JSON into any schema with AI](https://github.com/agentops-ai/jaiqu) - Automatically reformat any JSON into any schema with AI - AgentOps-AI/Jaiqu

7. [TOON vs JSON: AI Agent Performance Impact](https://www.linkedin.com/posts/aexaware_choosing-the-right-memory-format-can-make-activity-7401337717734686720-nahd) - 🚀 Choosing the right memory format can make or break your AI agent’s performance. In our latest blog...

8. [Cognitive Architectures for AI Agents: Long-Term Storage in ...](https://www.tredence.com/blog/memory-lakebase-as-a-short-and-longterm-storage) - Explore the shift toward Agentic AI memory in 2026. Learn how to leverage Databricks Lakebase and Mo...

9. [Memory in LangChain | Deep dive (python)](https://www.youtube.com/watch?v=70lqvTFh_Yg) - ConversationBufferMemory

ConversationBufferMemory is a memory utility in the Langchain package that...

10. [Preprint](https://shishirpatil.github.io/publications/memgpt-2023.pdf)

11. [AI agent memory | Databricks on AWS](https://docs.databricks.com/aws/en/generative-ai/agent-framework/stateful-agents) - AI agent memory. Memory lets AI agents remember information from earlier in the conversation or from...

12. [Is JSON Outdated? The Reasons Why the New LLM-Era Format "TOON" Saves Tokens](https://dev.to/akari_iku/is-json-outdated-the-reasons-why-the-new-llm-era-format-toon-saves-tokens-31e5) - TOON vs JSON: A Token-Efficient Data Format for LLM Applications ...

13. [What is JQ? Why Use it? - Port.io](https://www.port.io/glossary/jq) - JQ is a Turing-complete language that is used as a lightweight and flexible command-line utility to ...

14. [JSON vs TOON: Why AI Agents Prefer Token-Oriented Object Notation](https://www.linkedin.com/posts/jotheess-s_llmagents-rag-aiinfrastructure-activity-7404133277134946305-YhLU) - JSON vs TOON — Why AI Agents Are Quietly Switching Teams (A human-readable, LLM-approved breakdown) ...

15. [Memory Architectures for Long‑Term AI Agent Behavior - GoCodeo](https://www.gocodeo.com/post/memory-architectures-for-long-term-ai-agent-behavior) - Long‑term AI agent behavior through hybrid memory architectures: how to build, optimize, and leverag...

16. [Show HN: Write JSON processor queries (jq) in natural language](https://news.ycombinator.com/item?id=39881753)

17. [Managing Memory in AI Agents: Beyond the Context Window - Arize AI](https://arize.com/blog/how-to-manage-llm-context-windows-for-ai-agents/) - The querying layer is simple and composable: jq for structured JSON querying and transformation; gre...

18. [johannschopplich/toon: Token-Oriented Object Notation - GitHub](https://github.com/johannschopplich/toon) - 🎒 Token-Oriented Object Notation – JSON for LLMs at half the token cost - johannschopplich/toon

19. [AI supported extracting data from JSON - of Hans-Peter Störr](https://www.stoerr.net/blog/2024-11-04-using-AI-for-JQ.html) - How to automatically extract data from a JSON by using an AI model to generate a jq filter.

20. [Making LLM Agents Think Once, Then Act Fast | Everpure Blog](https://blog.purestorage.com/purely-technical/making-llm-agents-think-once-then-act-fast/) - Everpure Storage Copilot uses declarative, jq-powered workflows to let LLM agents plan once and act ...

21. [Overcoming context limits with TOON for multi-agent systems](https://www.linkedin.com/posts/shivam-johri_github-toon-formattoon-token-oriented-activity-7393350463141838849-nBJ0) - Last week's POC almost failed because of context limits 😬 I was testing a multi-agent research syste...

22. [I built a new plugin for LLM called llm-jq, which lets you pipe JSON into the tool and provide a short description of what you want, then it uses an LLM to generate a jq program and executes that against the JSON for you https://simonwillison.net/2024/...](https://community.nodebb.org/topic/de3dc721-ebb8-4d1a-9bf2-03f8af83dbe3/i-built-a-new-plugin-for-llm-called-llm-jq-which-lets-you-pipe-json-into-the-tool-and-provide-a-short-description-of-what-you-want-then-it-uses-an-llm-to-generate-a-jq-program-and-executes-that-against-the-json-for-you-https-simonwillison.net-2024-...) - I built a new plugin for LLM called llm-jq, which lets you pipe JSON into the tool and provide a sho...

23. [Best approaches for querying JSON files with LLMs - API](https://community.openai.com/t/best-approaches-for-querying-json-files-with-llms/1273008) - I'm trying to access a json file with 56 objects each with key/values that i want my assistant or re...

24. [Token-Oriented Object Notation (TOON) – Compact, human ... - GitHub](https://github.com/toon-format/toon) - Token-Oriented Object Notation is a compact, human-readable encoding of the JSON data model that min...

25. [Using jq for JSON Parsing and Manipulation in Shell Scripts](https://www.interserver.net/tips/kb/using-jq-for-json-parsing-and-manipulation-in-shell-scripts/) - In today's DevOps and automation landscape, working with JSON data in shell scripts is unavoidable. ...

26. [Stop Drowning in JSON: A Deep Dive into Berry Dev's jq MCP Server](https://skywork.ai/skypage/en/stop-drowning-json-jq-mcp-server/1981546798186160128) - Unlock the power of JSON with Berry Dev's jq MCP Server. Streamline data extraction for AI engineers...

27. [Optional TOON support for token-efficient structured context? #4005](https://github.com/microsoft/agent-framework/discussions/4005) - I'm looking at TOON (Token-Oriented Object Notation) as a token-efficient, lossless alternative to J...

28. [Run a prompt to generate and execute jq programs using ...](https://simonwillison.net/2024/Oct/27/llm-jq/) - llm-jq is a brand new plugin for LLM which lets you pipe JSON directly into the llm jq command along...

29. [jq MCP Server - LobeHub](https://lobehub.com/mcp/berrydev-ai-jq-mcp-server) - Provides MCP tools for JSON querying and JSON Schema retrieval for enhanced LLM agent context! Featu...

30. [TOON (Token-Oriented Object Notation) — The Smarter, Lighter ...](https://dev.to/abhilaksharora/toon-token-oriented-object-notation-the-smarter-lighter-json-for-llms-2f05) - TOON stands for Token-Oriented Object Notation — a modern, lightweight data format optimized for LLM...

