# What the LLM does, and what stops it

All data is simulated. This is not tax advice.

**Code decides. The LLM writes. A person approves.** The LLM is off by default, and everything works without it.

## Switch it on

| Setting | Local | Hosted |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | `groq` |
| `LLM_MODEL` | an installed model, such as `qwen2.5-coder:7b` | empty for `openai/gpt-oss-20b` |
| `GROQ_API_KEY` | not needed | your key, on the server only |

With `LLM_PROVIDER` empty or `off`, no request leaves the app.

## Column mapping

1. **A saved mapping comes first**, if a person approved this source and these headers before.
2. **Rules come next.** `config/columns.toml` lists known header names. A header is compared as a set of words, so
   `Inv. No.` and `Invoice Number` are the same. The values must also fit the field: a GSTIN column needs GSTINs.
3. **The LLM fills only the gaps.** It is offered the unused columns whose values fit, or "none".
4. **A person approves.** Every suggestion shows its reason and where it came from.

If several date or number formats fit and would give different values, none is suggested. The same is true when no date or
number column was recognised at all.

**The LLM never sees a real value.** It sees the shape: `27ZZZAA0000A1Z5` becomes `99AAAAA9999A9A9`. It does see the
headers, so a header that contains a name or number would be sent.

## Explanations and supplier messages

`config/wording.toml` has a standard sentence for each rule. Code fills in the values:

```text
Item {item_code} was invoiced at {invoiced_price} each. Order {order_number} agreed {agreed_price}.
```

When the LLM is used, it gets these sentences **with the placeholders still in them**. It rewrites the text and code
puts the values in afterwards. So the LLM cannot get an amount wrong, because it never has one.

Its text is then checked. It is refused if it:

- leaves out a placeholder or invents one
- adds any word that is not in our sentences or in a short list of linking words
- adds or drops a word such as "not"
- moves a value away from the words around it, such as swapping the ordered and received quantity
- contains a link, markup or a currency sign

A refused text is replaced by the standard one, and the answer says why. The standard explanation is always shown with
the result, also when there is an LLM text.

### Why the check is so strict

The first version had a list of forbidden words. In a trial, the local model wrote that a price "matches" the agreed
price when it did not, and the text passed. A list of bad words is never complete, so the check was turned around: only
known words are allowed.

The price is that an accepted text is usually the same as the standard one. With the local model it was in 30 of 33 cases. For money, a plain sentence that is right is
better than a nice one that may be wrong.

### What the check cannot promise

It compares words, not meaning. A text could join two true statements with a wrong "because". That is why a person
reads every message, and why approving one only marks it as ready to copy.

## When it fails

A timeout, a refused key, a full quota, a cut-off answer or an answer outside the schema all end the same way: the
rules or the standard text are used, and a note says why. Error messages never contain the key.

The database is not held open while the LLM is working. Before saving, the app checks again that the result is still
current.

## Limits

`config/limits.toml` allows 30 LLM requests per workspace and 90 in total per day. Groq's free plan allows 100 per day,
so one visitor cannot use it all up. Above the limit the app uses the rules and standard texts.

## Why Groq

Visitors may upload real files, so what a provider does with the data mattered most.

- **Groq** says it does not keep inputs and outputs by default, except for up to 30 days to solve reliability or abuse
  problems. It has a free plan and strict JSON schema output.
- **Google's free Gemini tier** says it uses content to improve its products, and people may read it.

Sources, read on 24 December 2026: [Groq data policy](https://console.groq.com/docs/your-data),
[Groq limits](https://console.groq.com/docs/rate-limits),
[Groq structured output](https://console.groq.com/docs/structured-outputs),
[Ollama structured output](https://docs.ollama.com/capabilities/structured-outputs).

**Not tested yet:** the Groq connection has only been tested with simulated answers, because there is no key. It has to be
tried with a real key before the public demo uses it.

Measured results: [evaluation.md](evaluation.md).
