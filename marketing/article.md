# What changes when the agent asks once?

Imagine an assistant choosing 20 products from a list of 100. The selection rule is already known. Should the model orchestrate 100 separate evaluations?

We tried both approaches through the official Python MCP client. We kept the required output fixed and shuffled batch sizes between trials. The individual path used 100 calls. One structured mission returned the same ordered IDs. Median exchanged application data dropped from 127,982 bytes to 5,537. [Read the raw measurements](../reports/v06/host.jsonl).

The useful change was moving the decision boundary. The host selects the objective, allowed sources and quality requirements. Local operators handle routine validation, filtering and ranking. The host can ask for a page of evidence if it needs to make a judgment.

Scheduling has a cost, too. We found the earlier numeric executor repeatedly created asynchronous work for integers that never waited on I/O. Reducing a bounded chunk before yielding cut median runtime for one million terms from 6.667 seconds to 0.354. A simple Python loop still won at 0.106 seconds. [Inspect the five baselines](../reports/v06/medians.md).

The more useful question for a real agent is how much work it can finish correctly within the same budget. We measured representations and elapsed time. Provider token consumption remains unknown. Our [job discovery sample](../reports/v06/jobs.json) also shows why quality matters. Several pages matched the verification rule, but there was insufficient evidence to certify the requested pay and geography together.

Try the [local demonstration](../README.md). We welcome controlled reproductions, especially workloads where batching loses.
