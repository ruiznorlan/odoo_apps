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
     * @param {() => Promise<T>} request
     * @returns {Promise<T>}
     */
    add(key, request) {
        if (!this.pending.has(key)) {
            const { promise, resolve, reject } = Promise.withResolvers();
            this.pending.set(key, promise);
            this.waiting.push(async () => {
                try {
                    resolve(await request());
                } catch (error) {
                    reject(error);
                } finally {
                    this.pending.delete(key);
                }
            });
            this.next();
        }
        return this.pending.get(key);
    }

    async next() {
        if (this.running >= this.limit || !this.waiting.length) {
            return;
        }
        this.running++;
        await this.waiting.shift()();
        this.running--;
        this.next();
    }
}
