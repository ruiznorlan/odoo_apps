// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

/**
 * Asks for the data of the pieces a few at a time, and only once for the pieces that ask for the same.
 */
export class RequestQueue {
    constructor(limit = 4) {
        this.limit = limit;
        this.running = 0;
        this.waiting = [];
        this.pending = new Map();
    }

    /**
     * @template T
     * @param {string} key the requests with the same key share their answer while it is on its way
     * @param {number} owner who asks: what it asked for before, if it has not been sent, is no longer needed and its
     *  promise is never settled
     * @param {() => Promise<T>} request
     * @returns {Promise<T>}
     */
    add(key, owner, request) {
        this.waiting = this.waiting.filter((task) => {
            if (task.key !== key) {
                task.owners.delete(owner);
            }
            if (!task.owners.size) {
                this.pending.delete(task.key);
            }
            return task.owners.size;
        });
        const waiting = this.waiting.find((task) => task.key === key);
        if (waiting) {
            waiting.owners.add(owner);
        } else if (!this.pending.has(key)) {
            const { promise, resolve, reject } = Promise.withResolvers();
            this.pending.set(key, promise);
            const run = async () => {
                try {
                    resolve(await request());
                } catch (error) {
                    reject(error);
                } finally {
                    this.pending.delete(key);
                }
            };
            this.waiting.push({ key, owners: new Set([owner]), run });
        }
        const promise = this.pending.get(key);
        this.next();
        return promise;
    }

    async next() {
        if (this.running >= this.limit || !this.waiting.length) {
            return;
        }
        this.running++;
        await this.waiting.shift().run();
        this.running--;
        this.next();
    }
}
