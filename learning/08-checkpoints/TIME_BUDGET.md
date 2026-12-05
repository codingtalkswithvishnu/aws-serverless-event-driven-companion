# Keep a batch inside an invocation budget

The baseline still uses a 30-second function, batch size five, 180-second visibility
and at most five concurrent intake invocations. Those are different controls.
The serial handler does not process 25 documents simultaneously merely because
there can be five batches of five records.

The runtime clients now set connect_timeout=1, read_timeout=2 and standard retry
mode with total_max_attempts=2, including the initial request. These socket and
retry settings bound individual waits under their supported behavior; they do
not create one absolute wall-clock deadline for the whole operation.

The invocation checks remaining time before starting another record and before
each S3 read, database read/transaction or relay publication. Its 7,500-ms reserve
is a conservative teaching admission rule. The wrapper is invocation-local and
does not carry a prior invocation's remaining time into a warm environment.

For a hypothetical measured 200-ms record, five serial records take about one
second before overhead. That ordinary case is very different from several slow
dependency attempts. If a record starts with 30 seconds remaining and a dependency
consumes 24 seconds, the handler must not begin another record with only six
seconds left. Its remaining messages are reported as failures for later delivery.
If time is short between a read and commit, the commit wrapper refuses to start.
A call already in progress can still finish ambiguously or exceed the budget;
durable receipts and replay-safe effects remain necessary.

Run `uv run --frozen pytest -q tests/test_budget.py`. The slow-first-record test
uses a controlled remaining-time clock and real SQLite state, then checks that
only the completed record changed state. The next test refuses a new dependency
call after the budget shrinks. Neither is a live timing benchmark.

Measure the local serial implementation separately:

```bash
uv run --frozen python tools/load_probe.py --records 50 --read-delay-ms 5
```

The output includes local duration, throughput and p95/p99 record latency, plus
the state/outbox counts. Its storage client is controlled. For AWS measurements,
retain code/configuration hashes, use representative inputs and collect queue
delay, active processing time, retry rate, contention and end-to-end completion
under the actual identities and quotas. Never present the local probe as Lambda
throughput or multiply its rate by a concurrency setting to claim cloud capacity.
