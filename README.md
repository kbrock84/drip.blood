# drip.blood

A small durable task worker for Braki, Neoblood and other clients. Written in Blood.

The initial milestone proves a local worker can outlive its client, restart after a simulated provider accepts a job, and recover the receipt without submitting the job a second time.

- [Worker architecture](https://github.com/kbrock84/neoblood/pull/49)
- [Initial transaction experiment](https://github.com/kbrock84/neoblood/pull/51)
- [Implementation review](https://github.com/kbrock84/drip.blood/pulls)
