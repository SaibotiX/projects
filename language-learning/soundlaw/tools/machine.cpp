// What a plain processor finds alone. Reads one family from machine.py, writes a book for each language.
// Simulated annealing over whole books: laws are added where they mend something, dropped, moved, joined,
// widened and narrowed. Only the words a change touches are run again, so it tries thousands a second.
#include <algorithm>
#include <array>
#include <bitset>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <iterator>
#include <map>
#include <random>
#include <set>
#include <sstream>
#include <string>
#include <vector>
using namespace std;
const int MOST = 46;                 // sounds in a word, checked where words grow
struct Word {
    uint16_t n = 0, a[MOST + 1];
    int size() const { return n; }
    uint16_t operator[](int i) const { return a[i]; }
    void clear() { n = 0; }
    void push_back(int x) { if (n <= MOST) a[n++] = uint16_t(x); }
    bool operator==(const Word& o) const { return n == o.n && equal(a, a + n, o.a); }
    bool operator!=(const Word& o) const { return !(*this == o); }
};
typedef bitset<512> Set;
mt19937_64 rng;
double unit() { return uniform_real_distribution<double>(0, 1)(rng); }
int below(int n) { return int(rng() % n); }
vector<string> name;                 // of each sound; the last four are V C T .
vector<int> kindOf;                  // 0 V, 1 C, 2 T
int S;                               // number of sounds; S+0..2 the kinds, S+3 any, S+4 the edge
const int STAR = 4;

uint64_t marks(const Word& w) { uint64_t m = 0; for (int i = 0; i < w.n; i++) m |= 1ull << (w.a[i] & 63); return m; }
struct Column {                      // all words at one stage, each with a mark for the sounds it holds
    vector<Word> w; vector<uint64_t> m;
    void set(size_t i, const Word& x) { w[i] = x; m[i] = marks(x); }
    const Word& operator[](size_t i) const { return w[i]; }
};

struct Part {                        // one place in a law
    vector<int> what;                // sounds, or one of S+0..S+4
    bool star = false;
    Set set;
    void ready() {
        set.reset();
        if (what[0] < S) for (int x : what) set[x] = 1;
        else for (int x = 0; x < S; x++) set[x] = what[0] == S + 3 || what[0] == S + kindOf[x];
    }
    bool edge() const { return what[0] == S + 4; }
    int cost() const { return int(what.size()) + star; }
    string text() const {
        string t;
        for (int x : what) t += (t.empty() ? "" : " ") + (x == S + 4 ? string("#") : name[x]);
        return (what.size() > 1 ? "{" + t + "}" : t) + (star ? "*" : "");
    }
};

struct Law {
    vector<Part> from, left, right;
    vector<vector<int>> to;          // one sound, or as many as the class it answers to
    vector<int> source;              // for each of "to": the part of "from" it answers to, or -1
    int cost; string text;
    vector<uint64_t> need;           // a word that lacks one of these cannot be touched
    bool may(uint64_t m) const { for (auto n : need) if (!(n & m)) return false; return true; }
    bool ready() {
        for (auto side : {&from, &left, &right}) for (auto& p : *side) {
            if (p.what.empty() || p.what.size() > 40) return false;
        }
        if (from.empty() && left.empty() && right.empty()) return false;
        source.clear();
        size_t next = 0;
        for (auto& t : to) {
            source.push_back(-1);
            if (t.size() > 1) {
                while (next < from.size() && from[next].what.size() < 2) next++;
                if (next == from.size() || from[next].what.size() != t.size()) return false;
                source.back() = int(next++);
            }
        }
        if (from.size() == to.size()) {      // a law that does nothing
            bool same = true;
            for (size_t i = 0; i < to.size(); i++) same &= from[i].what == to[i];
            if (same) return false;
        }
        cost = from.empty() + to.empty();
        for (auto side : {&from, &left, &right}) for (size_t i = 0; i < side->size(); i++) {
            Part& p = (*side)[i];
            int paired = -1;
            if (side == &from) for (size_t k = 0; k < to.size(); k++) if (source[k] == int(i)) paired = int(k);
            vector<pair<string, int>> order;
            for (size_t k = 0; k < p.what.size(); k++) order.push_back({p.what[k] < S ? name[p.what[k]] : "", int(k)});
            sort(order.begin(), order.end());
            for (size_t k = 1; k < order.size(); k++) if (order[k].first == order[k-1].first) return false;
            vector<int> w, t;
            for (auto& o : order) { w.push_back(p.what[o.second]); if (paired >= 0) t.push_back(to[paired][o.second]); }
            p.what = w;
            if (paired >= 0) to[paired] = t;
            p.ready();
            cost += p.cost();
        }
        for (auto& t : to) cost += int(t.size());
        need.clear();
        for (auto side : {&from, &left, &right}) for (auto& p : *side) if (!p.star && !p.edge()) {
            uint64_t m = 0;
            for (int x = 0; x < S; x++) if (p.set[x]) m |= 1ull << (x & 63);
            if (~m) need.push_back(m);
        }
        text.clear();
        for (auto& p : from) text += p.text() + " ";
        if (from.empty()) text += "0 ";
        text += ">";
        for (auto& t : to) { Part p; p.what = t; text += " " + p.text(); }
        if (to.empty()) text += " 0";
        if (left.size() + right.size()) {
            text += " /";
            for (auto& p : left) text += " " + p.text();
            text += " _";
            for (auto& p : right) text += " " + p.text();
        }
        return true;
    }
    bool behind(const Word& w, int at, int k) const {        // left[0..k] end just before "at"
        if (k < 0) return true;
        const Part& p = left[k];
        if (p.edge()) return at == 0;
        if (!p.star) return at > 0 && p.set[w[at-1]] && behind(w, at - 1, k - 1);
        for (int n = 0;; n++) {
            if (behind(w, at - n, k - 1)) return true;
            if (n == STAR || at - n <= 0 || !p.set[w[at-n-1]]) return false;
        }
    }
    bool ahead(const Word& w, int at, size_t k) const {
        if (k == right.size()) return true;
        const Part& p = right[k];
        if (p.edge()) return at == int(w.size());
        if (!p.star) return at < int(w.size()) && p.set[w[at]] && ahead(w, at + 1, k + 1);
        for (int n = 0;; n++) {
            if (ahead(w, at + n, k + 1)) return true;
            if (n == STAR || at + n >= int(w.size()) || !p.set[w[at+n]]) return false;
        }
    }
    bool fits(const Word& w, int i) const {
        int n = int(from.size());
        if (i + n > int(w.size())) return false;
        for (int k = 0; k < n; k++) if (!from[k].set[w[i+k]]) return false;
        return behind(w, i, int(left.size()) - 1) && ahead(w, i + n, 0);
    }
    bool run(const Word& w, Word& out) const {               // false: nothing changed
        int first = 0;
        while (first <= w.size() && !fits(w, first)) first++;
        if (first > w.size()) return false;
        bool any = false;
        out.clear();
        int n = int(from.size());
        for (int i = 0; i <= int(w.size());) {
            if (fits(w, i)) {
                any = true;
                for (size_t k = 0; k < to.size(); k++) {
                    if (source[k] < 0) { out.push_back(to[k][0]); continue; }
                    auto& a = from[source[k]].what;
                    out.push_back(to[k][find(a.begin(), a.end(), w[i + source[k]]) - a.begin()]);
                }
                if (n) { i += n; continue; }
            }
            if (i < int(w.size())) out.push_back(w[i]);
            i++;
        }
        return any;
    }
};

int distanceOf(const Word& a, const Word& b) {
    size_t s = 0, n = a.size(), m = b.size();
    while (s < n && s < m && a[s] == b[s]) s++;
    while (n > s && m > s && a[n-1] == b[m-1]) n--, m--;
    n -= s, m -= s;
    if (!n || !m) return int(n + m);
    int row[260];
    if (m > 250) return int(n + m);
    for (size_t j = 0; j <= m; j++) row[j] = int(j);
    for (size_t i = 1; i <= n; i++) {
        int last = row[0]; row[0] = int(i);
        for (size_t j = 1; j <= m; j++) {
            int t = row[j];
            row[j] = min(last + (a[s+i-1] != b[s+j-1]), min(row[j], row[j-1]) + 1);
            last = t;
        }
    }
    return row[m];
}
struct Edit { int at, old, now; };   // old or now is -1 for nothing
vector<Edit> align(const Word& a, const Word& b) {
    int n = int(a.size()), m = int(b.size());
    vector<vector<int>> d(n + 1, vector<int>(m + 1));
    for (int i = 0; i <= n; i++) for (int j = 0; j <= m; j++)
        d[i][j] = !i || !j ? i + j : min(d[i-1][j-1] + (a[i-1] != b[j-1]), min(d[i-1][j], d[i][j-1]) + 1);
    vector<Edit> out;
    while (n || m) {
        if (n && m && d[n][m] == d[n-1][m-1] + (a[n-1] != b[m-1])) { n--, m--; if (a[n] != b[m]) out.push_back({n, a[n], b[m]}); }
        else if (n && d[n][m] == d[n-1][m] + 1) n--, out.push_back({n, a[n], -1});
        else m--, out.push_back({n, -1, b[m]});
    }
    reverse(out.begin(), out.end());
    return out;
}

struct Book {
    vector<Word> old, now;
    set<string> shelf;               // laws of earlier books: they cost 2 here
    vector<Law> shelfLaws, laws;
    vector<Column> state;            // state[k][w]: word w after the first k laws
    vector<int> wrong;
    int length = 0;
    int price(const Law& l) { return shelf.count(l.text) ? min(2, l.cost) : l.cost; }
    void begin(vector<Law> with) {
        laws = with;
        state.assign(1, Column());
        state[0].w = old; state[0].m.resize(old.size());
        for (size_t w = 0; w < old.size(); w++) state[0].set(w, old[w]);
        for (auto& l : laws) {
            state.push_back(state.back());
            for (size_t w = 0; w < old.size(); w++) { Word o; if (l.run(state[state.size()-2][w], o)) state.back().set(w, o); }
        }
        wrong.clear(); length = 0;
        for (size_t w = 0; w < old.size(); w++) wrong.push_back(distanceOf(state.back()[w], now[w])), length += wrong.back();
        for (auto& l : laws) length += price(l);
    }
    // Replaces laws[i, i+out) by "in" and keeps it when the book gets longer by less than "slack".
    // The laws after the place are run again only for words that are different there.
    // "gone" are places of laws that move or go, "come" is a law that then acts on state "at": a word that
    // none of them touches stays as it is.
    bool attempt(int i, int out, const vector<Law>& in, double slack, vector<int> gone = {}, const Law* come = nullptr, int at = 0) {
        int change = 0;
        for (int k = 0; k < out; k++) change -= price(laws[i+k]);
        for (auto& l : in) change += price(l);
        int rest = int(laws.size()) - i - out;
        struct Path { int w; vector<Word> mid, tail; int wrong; };
        static vector<Path> paths; paths.clear();
        Word o;
        double most = slack;
        for (size_t w = 0; w < old.size(); w++) {
            if (come) {
                bool touched = come->may(state[at].m[w]) && come->run(state[at][w], o);
                for (int g : gone) touched = touched || state[g][w] != state[g+1][w];
                if (!touched) continue;
            }
            const Word& before = state[i+out][w];
            if (in.size() == 1 && !out) {
                if (!in[0].may(state[i].m[w]) || !in[0].run(before, o)) continue;
            } else if (in.empty() && out == 1 && state[i][w] == before) continue;
            Word x = state[i][w];
            vector<Word> mid;
            for (auto& l : in) { if (l.run(x, o)) x = o; if (x.size() > MOST) return false; mid.push_back(x); }
            if (x == before) {
                if (in.size() == 1 && out > 1) paths.push_back({int(w), {}, {}, wrong[w]});
                continue;
            }
            Path p{int(w), mid, {}, 0};
            bool met = false;
            uint64_t m = marks(x);
            for (int k = 0; k < rest; k++) {
                if (laws[i+out+k].may(m) && laws[i+out+k].run(x, o)) x = o, m = marks(x);
                if (x.size() > MOST) return false;
                if (x == state[i+out+k+1][w]) { met = true; break; }
                p.tail.push_back(x);
            }
            p.wrong = met ? wrong[w] : distanceOf(x, now[w]);
            change += p.wrong - wrong[w];
            if (change > most + 25) return false;            // words are in no order: this will not turn
            paths.push_back(move(p));
        }
        if (change >= most) return false;
        // Take it over.
        vector<Column> fresh;
        fresh.reserve(in.size());
        for (size_t k = 0; k < in.size(); k++) fresh.push_back(state[i+out]);
        for (auto& p : paths) {
            for (size_t k = 0; k < p.mid.size(); k++) fresh[k].set(p.w, p.mid[k]);
            for (size_t k = 0; k < p.tail.size(); k++) state[i+out+k+1].set(p.w, p.tail[k]);
            wrong[p.w] = p.wrong;
        }
        if (in.empty() && out) {     // the state before the gap also stands for the one after it
            state.erase(state.begin() + i + 1, state.begin() + i + out + 1);
        } else {
            // words not in "paths" went through unchanged, so every state between is found by running
            if (in.size() > 1) for (size_t w = 0; w < old.size(); w++) {
                Word x = state[i][w];
                for (size_t k = 0; k < in.size(); k++) { if (in[k].run(x, o)) x = o; fresh[k].set(w, x); }
            }
            state.erase(state.begin() + i + 1, state.begin() + i + out + 1);
            state.insert(state.begin() + i + 1, make_move_iterator(fresh.begin()), make_move_iterator(fresh.end()));
        }
        laws.erase(laws.begin() + i, laws.begin() + i + out);
        laws.insert(laws.begin() + i, in.begin(), in.end());
        length += change;
        return true;
    }
    int errorWord() {
        for (int t = 0; t < 200; t++) { int w = below(int(old.size())); if (wrong[w]) return w; }
        return -1;
    }
    Part part(int x) { Part p; p.what = {x}; return p; }
    int loose(int x) { double r = unit(); return r < .55 ? x : r < .93 ? S + kindOf[x] : S + 3; }
    // A context as found around a place of a word, more or less exact.
    void around(Law& l, const Word& w, int a, int b) {
        double r = unit();
        int nl = r < .35 ? 0 : r < .8 ? 1 : 2;
        r = unit();
        int nr = r < .35 ? 0 : r < .8 ? 1 : 2;
        for (int k = 1; k <= nl; k++) {
            if (a - k < 0) { l.left.insert(l.left.begin(), part(S + 4)); break; }
            l.left.insert(l.left.begin(), part(loose(w[a-k])));
        }
        for (int k = 0; k < nr; k++) {
            if (b + k >= int(w.size())) { l.right.push_back(part(S + 4)); break; }
            l.right.push_back(part(loose(w[b+k])));
        }
        if (unit() < .1) {           // something in a syllable further on or back
            Part c = part(S + 1), v = part(S); c.star = true;
            if (unit() < .5) { l.right = {c, v}; if (unit() < .5) l.right.push_back(c), l.right.push_back(part(S + 4)); }
            else { l.left = {v, c}; if (unit() < .5) l.left.insert(l.left.begin(), {part(S + 4), c}); }
        }
    }
    bool mend(int& i, Law& l) {      // a law that mends an error of some word at some place of the book
        int w = errorWord();
        if (w < 0) return false;
        i = below(int(laws.size()) + 1);
        const Word& x = state[i][w];
        auto edits = align(x, now[w]);
        if (edits.empty()) return false;
        size_t e = below(int(edits.size()));
        int a = edits[e].at, b = a;
        auto take = [&](const Edit& d) {
            if (d.old >= 0) l.from.push_back(part(d.old)), b = d.at + 1;
            if (d.now >= 0) l.to.push_back({d.now});
        };
        take(edits[e]);
        if (unit() < .3 && e + 1 < edits.size() && edits[e+1].at == b) take(edits[e+1]);
        around(l, x, a, b);
        return true;
    }
    // The best class for one place of the context of a law: every sound there that mends more than it spoils.
    bool classify(int& i, Law& l) {
        if (!mend(i, l) || l.from.size() != 1) return false;
        int x = l.from[0].what[0], y = l.to.empty() ? -1 : l.to[0][0];
        if (l.to.size() > 1) return false;
        int where = below(5);        // the sound before, after, two before, two after, the first of the word
        vector<int> net(S, 0);
        for (size_t w = 0; w < old.size(); w++) {
            const Word& s = state[i][w];
            if (find(s.a, s.a + s.n, x) == s.a + s.n) continue;
            vector<int> becomes(s.a, s.a + s.n);
            if (s != now[w]) for (auto& e : align(s, now[w])) if (e.old >= 0) becomes[e.at] = e.now;
            for (int k = 0; k < int(s.size()); k++) if (s[k] == x) {
                int at = where == 0 ? k - 1 : where == 1 ? k + 1 : where == 2 ? k - 2 : where == 3 ? k + 2 : k > 0 ? 0 : -1;
                if (at < 0 || at >= int(s.size())) continue;
                net[s[at]] += becomes[k] == y ? 1 : becomes[k] == x ? -1 : 0;
            }
        }
        Part c;
        for (int s = 0; s < S; s++) if (net[s] > 1) c.what.push_back(s);
        if (c.what.empty()) return false;
        l.left.clear(), l.right.clear();
        Part any = part(S + 3);
        if (where == 0) l.left = {c};
        if (where == 1) l.right = {c};
        if (where == 2) l.left = {c, any};
        if (where == 3) l.right = {any, c};
        if (where == 4) { any.star = true; l.left = {part(S + 4), c, any}; }
        return true;
    }
    bool join(const Law& a, const Law& b, Law& l) {          // one law for two that differ in one or two places
        if (a.from.size() != b.from.size() || a.to.size() != b.to.size() || a.left.size() != b.left.size()
            || a.right.size() != b.right.size()) return false;
        l = a;
        int differ = 0;
        auto mix = [&](vector<Part>& x, const vector<Part>& y) {
            for (size_t k = 0; k < x.size(); k++) if (x[k].what != y[k].what || x[k].star != y[k].star) {
                if (x[k].what[0] >= S || y[k].what[0] >= S || x[k].star != y[k].star) return false;
                differ++;
                for (int s : y[k].what) if (find(x[k].what.begin(), x[k].what.end(), s) == x[k].what.end()) x[k].what.push_back(s);
            }
            return true;
        };
        if (a.to != b.to) {          // in parallel
            if (a.from.size() != 1 || a.to.size() != 1) return false;
            vector<int> t;
            auto add = [&](const Law& q) {
                for (size_t k = 0; k < q.from[0].what.size(); k++) t.push_back(q.to[0].size() > 1 ? q.to[0][k] : q.to[0][0]);
            };
            if (a.from[0].what[0] >= S || b.from[0].what[0] >= S) return false;
            add(a), add(b);
            l.from[0].what.insert(l.from[0].what.end(), b.from[0].what.begin(), b.from[0].what.end());
            l.to[0] = t;
            differ++;
        } else {
            for (auto& t : a.to) if (t.size() > 1) return false;
            if (!mix(l.from, b.from)) return false;
        }
        return mix(l.left, b.left) && mix(l.right, b.right) && differ <= 2;
    }
    bool bend(Law& l) {              // a small change of one law
        double r = unit();
        auto& side = unit() < .5 ? l.left : l.right;
        if (r < .2) { if (side.empty()) return false; side.erase(unit() < .5 ? side.begin() : side.end() - 1); return true; }
        if (r < .35) {
            if (side.size() > 3) return false;
            Part p = part(unit() < .5 ? below(S) : S + below(5));
            if (unit() < .15 && !p.edge()) p.star = true;
            bool front = unit() < .5;
            if (p.edge()) front = &side == &l.left;
            side.insert(front ? side.begin() : side.end(), p);
            return edges(l);
        }
        bool target = r > .7;
        auto& ps = target ? l.from : side;
        if (ps.empty()) return false;
        int k = below(int(ps.size()));
        Part& p = ps[k];
        if (target) {
            int t = -1;
            for (size_t j = 0; j < l.to.size(); j++) if (l.source[j] == k) t = int(j);
            if (p.what.size() == 1 && l.to.size() == 1 && l.from.size() == 1 && unit() < .5) t = 0;
            if (unit() < .45 && p.what.size() > 1) {
                int m = below(int(p.what.size()));
                p.what.erase(p.what.begin() + m);
                if (t >= 0) l.to[t].erase(l.to[t].begin() + m);
            } else if (unit() < .3 && l.to.size()) {
                auto& q = l.to[below(int(l.to.size()))];
                q[below(int(q.size()))] = below(S);
            } else {
                p.what.push_back(below(S));
                if (t >= 0) l.to[t].push_back(below(S));
            }
            return !p.what.empty();
        }
        if (p.edge()) return false;
        if (unit() < .12) { p.star = !p.star; return true; }
        if (p.what[0] >= S || unit() < .15) { p.what = {unit() < .5 ? below(S) : S + below(4)}; return true; }
        if (unit() < .45 && p.what.size() > 1) p.what.erase(p.what.begin() + below(int(p.what.size())));
        else p.what.push_back(below(S));
        return true;
    }
    bool edges(const Law& l) {
        for (size_t k = 1; k < l.left.size(); k++) if (l.left[k].edge()) return false;
        for (size_t k = 0; k + 1 < l.right.size(); k++) if (l.right[k].edge()) return false;
        int a = 0, b = 0;
        for (auto& p : l.left) a += p.star;
        for (auto& p : l.right) b += p.star;
        return a < 3 && b < 3;
    }
    long anneal(double seconds, double hot) {
        auto start = chrono::steady_clock::now();
        vector<Law> best = laws; int least = length; long tries = 0; double heat = hot;
        for (;; tries++) {
            if (tries % 64 == 0) {
                double t = chrono::duration<double>(chrono::steady_clock::now() - start).count() / seconds;
                if (t >= 1) break;
                heat = t < .9 ? hot * pow(.05, t / .9) : 0;
            }
            if (length < least) least = length, best = laws;
            double slack = heat > 0 ? -log(1 - unit()) * heat : 0, r = unit();
            int n = int(laws.size()), i = 0;
            Law l;
            if (r < .4 || !n) {
                if (!shelfLaws.empty() && unit() < .1) l = shelfLaws[below(int(shelfLaws.size()))], i = below(n + 1);
                else if (unit() < .1 ? !classify(i, l) : !mend(i, l)) continue;
                if (n >= 300 || !edges(l) || !l.ready()) continue;
                bool over = n && i < n && unit() < .15;      // in place of a law, not only beside it
                attempt(i, over, {l}, slack);
            } else if (r < .47) {
                attempt(below(n), 1, {}, slack);
            } else if (r < .55 && n > 1) {                   // move
                i = below(n); int j = min(n - 1, i + 1 + below(5));
                if (i == j) continue;
                vector<Law> in(laws.begin() + i, laws.begin() + j + 1);
                bool later = unit() < .5;
                if (later) rotate(in.begin(), in.begin() + 1, in.end()); else rotate(in.begin(), in.end() - 1, in.end());
                l = later ? laws[i] : laws[j];
                attempt(i, j - i + 1, in, slack, {later ? i : j}, &l, later ? j + 1 : i);
            } else if (r < .65 && n > 1) {
                i = below(n); int j = below(n);
                if (i == j || !join(laws[i], laws[j], l) || !l.ready()) continue;
                if (i > j) swap(i, j);
                if (j - i > 8) continue;
                vector<Law> in(laws.begin() + i + 1, laws.begin() + j);
                bool early = unit() < .5;
                in.insert(early ? in.begin() : in.end(), l);
                attempt(i, j - i + 1, in, slack, {i, j}, &l, early ? i : j + 1);
            } else {
                i = below(n);
                l = laws[i];
                if (!bend(l) || !edges(l) || l.left.size() > 5 || l.right.size() > 5 || !l.ready()) continue;
                attempt(i, 1, {l}, slack);
            }
        }
        if (length < least) best = laws;
        begin(best);
        return tries;
    }
};

int main(int argc, char** argv) {
    // Input: number of sounds; name and kind of each; then for each book its key, size, and pairs of lines.
    double seconds = atof(argv[1]);
    cin >> S;
    name.resize(S + 4); kindOf.resize(S);
    for (int i = 0; i < S; i++) cin >> name[i] >> kindOf[i];
    name[S] = "V", name[S+1] = "C", name[S+2] = "T", name[S+3] = ".";
    string key; int n; double part;
    vector<Law> family;
    while (cin >> key >> n >> part) {
        Book b;
        rng.seed(hash<string>()(key));
        for (int i = 0; i < 2 * n; i++) {
            int m, x; cin >> m; Word w; while (m--) cin >> x, w.push_back(x);
            if (w.size() > MOST) { cerr << "a word is too long" << endl; return 1; }
            (i % 2 ? b.now : b.old).push_back(w);
        }
        for (auto& l : family) if (b.shelf.insert(l.text).second && l.cost > 2) b.shelfLaws.push_back(l);
        b.begin({});
        int empty = b.length;
        long tries = b.anneal(seconds * part * .7, 3);
        int first = b.length;
        tries += b.anneal(seconds * part * .3, 1);
        cout << "= " << key << "\n";
        for (auto& l : b.laws) cout << l.text << "\n", family.push_back(l);
        cout << flush;
        cerr << key << " without laws " << empty << ", first run " << first << ", end " << b.length << ", laws "
             << b.laws.size() << ", tries " << tries << endl;
    }
}
