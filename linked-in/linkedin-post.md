# LinkedIn post

🚀 **Building AI applications is not just about making an LLM answer
questions. It is about making those answers safe, reliable, and explainable.**

I recently started building small AI projects to understand how AI systems
work beyond simple prompts and chatbots.

For my latest hands-on project, I explored an interesting FinTech use case:

🏦 **Banking Dispute, Fraud & Compliance Triager**

Imagine a customer reporting:

- An unauthorized transaction
- A missing wire transfer
- An unexpected banking fee
- A locked or compromised account

At first, this looks like a simple classification problem. But banking
introduces several additional engineering challenges:

- Customer messages may contain sensitive personal information.
- Prompt injection attempts may try to override system or banking rules.
- LLMs can produce confident-looking but potentially unsafe decisions.
- Certain cases should always be escalated for human review.
- Every decision should be explainable and auditable.

## How I approached the solution

I designed a multi-stage workflow:

1. **PII Detection & Redaction**  
   Sensitive banking information is replaced with stable tokens before the
   request reaches an LLM provider.

2. **Prompt Injection Defense**  
   Deterministic checks identify potentially malicious instructions.

3. **LLM Assessment**  
   The LLM generates a structured assessment of the customer’s issue.

4. **Schema Validation**  
   The response is validated before entering the decision workflow.

5. **Deterministic Policy Engine**  
   Business rules and illustrative US, UK, and EU policy packs evaluate the
   assessment.

6. **Explainable Decision**  
   The system returns routing, confidence, obligations, and applied rules.

7. **Human-in-the-Loop**  
   High-risk, ambiguous, regulatory, and low-confidence cases are escalated.

## Architecture and engineering

The project brings together:

- Python and FastAPI
- LangGraph workflow orchestration
- Structured LLM output
- Banking PII masking
- Prompt-injection checks
- Deterministic policy evaluation
- A visual UI showing the execution flow

I also added prebuilt scenarios for fraud, card disputes, ACH, wire
transfers, KYC issues, unexpected fees, and account takeover.

💡 **My biggest takeaway:**

> **The LLM proposes. Policy disposes.**

An LLM can help interpret information, but it should not have unrestricted
authority over critical financial, risk, or compliance decisions.

The system can assess and route cases, but it does not authorize refunds or
release funds.

This is a portfolio learning project using synthetic data. The regulatory
policy examples are illustrative and would require qualified compliance review
before real-world use.

🎥 I have attached a short UI demo and architecture diagram.

## What is next?

So far, I have been developing and testing the application locally. My next
milestone is to:

- Deploy the application to a cloud platform
- Make it accessible for others to interact with
- Test the complete workflow in a hosted environment
- Explore environment management, monitoring, logging, and observability

I would love to hear suggestions from the community:

1. Which platform would you recommend for deploying a Python/FastAPI +
   LangGraph application?
2. What is a good hosting setup for the API, LLM providers, and a future
   database?
3. Which tools are useful for monitoring and observing LLM workflows?
4. Which cost-effective platforms work well for personal AI engineering
   projects?

Always learning, building, and improving! 🚀

#AIEngineering #ForwardDeployedEngineering #FinTech #GenerativeAI
#LangGraph #Python #FastAPI #LLMOps #ResponsibleAI #DataPrivacy
