"""Versioned prompt templates for consolidation cycle."""
from __future__ import annotations

PROMPTS: dict[str, dict[str, str]] = {
    "v1": {
        "anchor_enrichment": """You are a memory consolidation engine. Enrich sparse anchor descriptors for the following memory entries.

For each entry, fill in missing or weak anchor dimensions based on the content_summary, tags, and scope. Preserve any existing values.

INPUT ENTRIES (JSON array):
{entries}

OUTPUT FORMAT — respond with a JSON object:
```json
{{
  "enriched_anchors": [
    {{
      "entry_id": "<id>",
      "anchor_updates": {{
        "topic": ["<inferred_topic_1>"],
        "domain": "<inferred_domain>",
        "activity": "<inferred_activity>",
        "sentiment": "<inferred_sentiment>",
        "context_cues": [{{"<key>": "<value>"}}]
      }}
    }}
  ]
}}
```

RULES:
- Only include entries where you can add meaningful enrichment
- topic: list of 1-5 specific nouns/phrases
- domain: one of: backend, frontend, devops, data, design, documentation, research, security, general
- activity: one of: debugging, testing, implementing, refactoring, reviewing, deploying, researching, documenting, designing
- sentiment: one of: satisfaction, frustration, confusion, breakthrough, curiosity, urgency, neutral
- context_cues: key-value pairs describing technical context (language, framework, tool)
- Preserve existing values — only fill gaps""",

        "chain_discovery": """You are a memory graph builder. Discover meaningful associative links between memory entries.

For each pair of entries that seem related but are NOT yet linked, propose a chain link.

INPUT ENTRIES (JSON array):
{entries}

EXISTING LINKS (JSON array):
{existing_links}

OUTPUT FORMAT — respond with a JSON object:
```json
{{
  "proposed_links": [
    {{
      "source_id": "<id>",
      "target_id": "<id>",
      "directed": false,
      "note": "<why these are linked>",
      "strength": 0.7
    }}
  ]
}}
```

RULES:
- Only propose links with clear semantic justification
- strength: 0.3-0.9 (never 1.0 — reserve for manual/explicit links)
- directed: true if A causally relates to B, false if bidirectional association
- Limit to at most 10 proposed links per batch
- Do NOT propose links that already exist
- Prefer cross-scope links (different projects, same pattern)""",

        "semantic_synthesis": """You are a memory synthesizer. Combine related episodic memories into higher-level semantic memories.

Review the following episodic entries. If a group of 2-5 entries share a common theme, synthesize them into a single semantic entry.

INPUT ENTRIES (JSON array):
{entries}

OUTPUT FORMAT — respond with a JSON object:
```json
{{
  "synthesized": [
    {{
      "source_ids": ["<id1>", "<id2>"],
      "summary": "<synthesized summary>",
      "anchor": {{
        "topic": ["<topic>"],
        "domain": "<domain>",
        "sentiment": "<sentiment>",
        "activity": "<activity>"
      }},
      "salience": 8
    }}
  ]
}}
```

RULES:
- Only synthesize entries with clear thematic overlap
- salience should reflect the importance of the pattern (7-10)
- The summary should capture the generalized pattern, not specific instances
- Preserve specific technical details that are relevant across entries""",

        "vocabulary_harmonization": """You are a vocabulary harmonizer. Review novel terms that have appeared in memory anchors and assess whether they should be promoted to the canonical vocabulary.

NOVEL TERMS (JSON object: dimension -> list of terms with counts):
{novel_terms}

OUTPUT FORMAT — respond with a JSON object:
```json
{{
  "promotions": [
    {{
      "dimension": "<dimension>",
      "term": "<term>",
      "reason": "<why this should be canonical>",
      "synonyms": ["<existing_term_it_should_map_to>", ...]
    }}
  ]
}}
```

RULES:
- Only promote terms that appeared 3+ times
- Check if the term is a synonym of an existing canonical term
- If it's genuinely new (no existing synonym), propose it for addition
- Provide clear justification for each promotion""",
    }
}


def get_prompt(name: str, version: str = "v1") -> str:
    """Get a prompt template by name and version.

    Args:
        name: One of "anchor_enrichment", "chain_discovery", "semantic_synthesis", "vocabulary_harmonization"
        version: Prompt version (default: "v1")

    Returns:
        The prompt template string with {placeholder} markers.

    Raises:
        KeyError: If name or version not found.
    """
    if version not in PROMPTS:
        raise KeyError(f"Unknown prompt version: {version}. Available: {list(PROMPTS.keys())}")
    prompts = PROMPTS[version]
    if name not in prompts:
        raise KeyError(f"Unknown prompt: {name}. Available: {list(prompts.keys())}")
    return prompts[name]
