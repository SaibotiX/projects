// silt: reads evidence files for minesilt. Three modes, each writing JSON lines to stdout:
//   silt carve FILE THREADS    stdin: "height seedhash" lines. Finds mining blobs, seeds, stratum
//                              messages and wallet addresses anywhere in the file.
//   silt residue FILE THREADS DEPTH   stdin: the same lines, in the order to try them. Finds pages
//                              of RandomX cache or dataset made from one of those seeds.
//   silt hash                  stdin: "seedhash blob" lines. Writes the RandomX hash of each.
// The evidence is mapped read-only and never written.
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <iostream>
#include <map>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <string>
#include <thread>
#include <unordered_map>
#include <utility>
#include <vector>

#include "dataset.hpp"
#include "randomx.h"

using std::string;
using std::vector;

namespace {

constexpr size_t kPage = 4096, kLine = 64, kItemsPerPage = kPage / kLine;

struct Seed {
  uint64_t height;
  uint8_t hash[32];
};

struct Evidence {
  const uint8_t* data = nullptr;
  size_t size = 0;
  explicit Evidence(const char* path) {
    int fd = open(path, O_RDONLY);
    if (fd < 0) throw std::runtime_error(string("cannot open: ") + strerror(errno));
    off_t end = lseek(fd, 0, SEEK_END);
    if (end <= 0) throw std::runtime_error("file is empty or has no size");
    size = static_cast<size_t>(end);
    void* map = mmap(nullptr, size, PROT_READ, MAP_PRIVATE, fd, 0);
    close(fd);
    if (map == MAP_FAILED) throw std::runtime_error(string("cannot map: ") + strerror(errno));
    madvise(map, size, MADV_SEQUENTIAL);
    data = static_cast<const uint8_t*>(map);
  }
};

int hex_digit(uint8_t c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

string to_hex(const uint8_t* p, size_t n) {
  static const char* digits = "0123456789abcdef";
  string out;
  out.reserve(2 * n);
  for (size_t i = 0; i < n; i++) {
    out += digits[p[i] >> 4];
    out += digits[p[i] & 15];
  }
  return out;
}

bool from_hex(const uint8_t* p, size_t n, uint8_t* out) {
  for (size_t i = 0; i < n; i++) {
    int hi = hex_digit(p[2 * i]), lo = hex_digit(p[2 * i + 1]);
    if (hi < 0 || lo < 0) return false;
    out[i] = static_cast<uint8_t>(hi << 4 | lo);
  }
  return true;
}

vector<uint8_t> unhex(const string& s) {
  vector<uint8_t> out(s.size() / 2);
  if (s.size() % 2 || !from_hex(reinterpret_cast<const uint8_t*>(s.data()), out.size(), out.data()))
    throw std::runtime_error("bad hex on stdin");
  return out;
}

vector<Seed> read_seeds() {
  vector<Seed> seeds;
  uint64_t height;
  string hash;
  while (std::cin >> height >> hash) {
    auto raw = unhex(hash);
    if (raw.size() != 32) throw std::runtime_error("a seed is not 32 bytes");
    Seed s{height, {}};
    memcpy(s.hash, raw.data(), 32);
    seeds.push_back(s);
  }
  return seeds;
}

int distinct_bytes(const uint8_t* p, size_t n) {
  uint64_t seen[4] = {};
  for (size_t i = 0; i < n; i++) seen[p[i] >> 6] |= 1ull << (p[i] & 63);
  int count = 0;
  for (uint64_t w : seen) count += __builtin_popcountll(w);
  return count;
}

// ---- carve ----------------------------------------------------------------------------------

// A Monero mining blob: major, minor, 5-byte varint time, 32-byte previous block id, 4-byte nonce,
// 32-byte tree root, varint transaction count. Returns its length, or 0. The previous id is checked
// against the chain later; this only has to keep the candidates few.
size_t blob_length(const uint8_t* p, size_t room) {
  if (room < 76 || p[0] < 12 || p[0] > 20 || p[1] < p[0] || p[1] > p[0] + 4) return 0;
  if (!(p[2] & p[3] & p[4] & p[5] & 0x80) || p[6] < 5 || p[6] > 7) return 0;
  if (distinct_bytes(p + 7, 32) < 20 || distinct_bytes(p + 43, 32) < 20) return 0;
  size_t n = 75;
  while (n < room && n < 78 && (p[n] & 0x80)) n++;
  return n < room && !(p[n] & 0x80) ? n + 1 : 0;
}

struct Find {
  uint64_t offset, count;
};
using Finds = std::map<std::pair<string, string>, Find>;  // (kind, value)

bool printable(uint8_t c) { return c >= 0x20 && c < 0x7f; }

// The outermost {...} around offset at, on one printable line; empty if it is not whole.
string enclosing_object(const Evidence& e, size_t at) {
  constexpr size_t kReach = 8192;
  size_t start = at;
  bool found = false;
  int depth = 0;
  for (size_t i = at; i-- > 0 && at - i < kReach && printable(e.data[i]);) {
    if (e.data[i] == '}') depth++;
    if (e.data[i] == '{') {
      if (depth) depth--;
      else start = i, found = true;
    }
  }
  if (!found) return "";
  depth = 0;
  bool quoted = false;
  for (size_t i = start; i < e.size && i - start < kReach && printable(e.data[i]); i++) {
    uint8_t c = e.data[i];
    if (quoted) {
      if (c == '\\') i++;
      else if (c == '"') quoted = false;
    } else if (c == '"') quoted = true;
    else if (c == '{') depth++;
    else if (c == '}' && --depth == 0)
      return string(reinterpret_cast<const char*>(e.data + start), i - start + 1);
  }
  return "";
}

// What the two bytes at an offset can be the start of. Nearly all offsets are ruled out here.
enum Start : uint8_t { kBlob = 1, kSeed = 2, kHex = 4, kMessage = 8, kAddress = 16 };

struct Carver {
  const Evidence& e;
  const vector<Seed>& seeds;
  vector<uint8_t> starts = vector<uint8_t>(65536);
  bool base58[256] = {};

  Carver(const Evidence& evidence, const vector<Seed>& known) : e(evidence), seeds(known) {
    for (const char* c = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"; *c; c++)
      base58[static_cast<uint8_t>(*c)] = true;
    for (int a = 0; a < 256; a++)
      for (int b = 0; b < 256; b++) {
        uint8_t& s = starts[a << 8 | b];
        if (a >= 12 && a <= 20 && b >= a && b <= a + 4) s |= kBlob;
        if (hex_digit(a) >= 0 && hex_digit(b) >= 0) s |= kHex;
        if (a == '"' && (b == 'm' || b == 'j')) s |= kMessage;
        if ((a == '4' || a == '8') && base58[b]) s |= kAddress;
      }
    for (auto& s : seeds) starts[s.hash[0] << 8 | s.hash[1]] |= kSeed;
  }

  static void add(Finds& finds, const char* kind, string value, size_t offset) {
    finds.try_emplace({kind, std::move(value)}, Find{offset, 0}).first->second.count++;
  }

  static void add_blob(Finds& finds, const char* kind, uint8_t* blob, size_t n, size_t offset) {
    memset(blob + 39, 0, 4);  // the nonce differs in every worker's copy of one job
    add(finds, kind, to_hex(blob, n), offset);
  }

  void add_seed(Finds& finds, const uint8_t* p, const char* kind, size_t offset) const {
    for (auto& s : seeds)
      if (!memcmp(p, s.hash, 32)) add(finds, kind, std::to_string(s.height), offset);
  }

  void look(Finds& finds, size_t i, uint8_t start) const {
    const uint8_t* p = e.data + i;
    size_t room = e.size - i;
    uint8_t raw[80];
    if (start & kBlob) {
      if (size_t n = blob_length(p, room)) {
        memcpy(raw, p, n);
        add_blob(finds, "blob", raw, n, i);
      }
    }
    if (start & kSeed && room >= 32) add_seed(finds, p, "seed", i);
    if (start & kHex && room >= 64 && from_hex(p, 2, raw)) {
      if (starts[raw[0] << 8 | raw[1]] & kSeed && from_hex(p, 32, raw))
        add_seed(finds, raw, "seed_hex", i);
      if (starts[raw[0] << 8 | raw[1]] & kBlob && room >= 152 && from_hex(p, 76, raw)) {
        size_t have = 76;
        while (have < 79 && room >= 2 * have + 2 && from_hex(p + 2 * have, 1, raw + have)) have++;
        if (size_t n = blob_length(raw, have)) add_blob(finds, "blob_hex", raw, n, i);
      }
    }
    if (start & kMessage && room > 9 && (!memcmp(p, "\"method\"", 8) || !memcmp(p, "\"job\"", 5))) {
      string text = enclosing_object(e, i);
      if (!text.empty())
        add(finds, "json", to_hex(reinterpret_cast<const uint8_t*>(text.data()), text.size()), i);
    }
    if (start & kAddress && (i == 0 || !base58[p[-1]])) {
      size_t n = 0;
      while (n < room && n < 107 && base58[p[n]]) n++;
      if (n == 95 || n == 106) add(finds, "address", string(reinterpret_cast<const char*>(p), n), i);
    }
  }

  void scan(Finds& finds, size_t from, size_t to) const {
    for (size_t i = from; i < to && i + 1 < e.size; i++)
      if (uint8_t start = starts[e.data[i] << 8 | e.data[i + 1]]) look(finds, i, start);
  }
};

int carve(const Evidence& e, const vector<Seed>& seeds, unsigned threads) {
  constexpr size_t kChunk = 64 << 20;
  Carver carver(e, seeds);
  std::atomic<size_t> next{0};
  std::mutex merge;
  Finds finds;
  vector<std::thread> workers;
  for (unsigned t = 0; t < threads; t++)
    workers.emplace_back([&] {
      Finds mine;
      for (size_t from; (from = kChunk * next++) < e.size;) carver.scan(mine, from, from + kChunk);
      std::lock_guard<std::mutex> hold(merge);
      for (auto& [key, f] : mine) {
        auto& all = finds.try_emplace(key, Find{f.offset, 0}).first->second;
        all.offset = std::min(all.offset, f.offset);
        all.count += f.count;
      }
    });
  for (auto& w : workers) w.join();
  for (auto& [key, f] : finds)
    printf("{\"kind\":\"%s\",\"value\":\"%s\",\"offset\":%lu,\"count\":%lu}\n", key.first.c_str(),
           key.second.c_str(), f.offset, f.count);
  return 0;
}

// ---- residue --------------------------------------------------------------------------------

struct Range {
  size_t offset, length;
  uint64_t address;
};

template <class T>
T load(const uint8_t* p) {
  T v;
  memcpy(&v, p, sizeof v);
  return v;
}

// Where memory pages lie in the file: ELF core dumps and LiME images carry headers that shift them.
vector<Range> memory_ranges(const Evidence& e, string& format) {
  vector<Range> out;
  const uint8_t* d = e.data;
  if (e.size > 64 && !memcmp(d, "\x7f" "ELF\x02\x01", 6)) {
    format = "elf";
    uint64_t table = load<uint64_t>(d + 32);
    uint16_t entry = load<uint16_t>(d + 54);
    uint64_t count = load<uint16_t>(d + 56);
    uint64_t sections = load<uint64_t>(d + 40);
    if (count == 0xffff && sections && sections <= e.size && e.size - sections >= 48)
      count = load<uint32_t>(d + sections + 44);
    for (uint64_t i = 0; i < count && entry >= 56 && table <= e.size; i++) {
      if (i * entry + 56 > e.size - table) break;
      const uint8_t* h = d + table + i * entry;
      uint64_t offset = load<uint64_t>(h + 8), length = load<uint64_t>(h + 32);
      if (load<uint32_t>(h) != 1 || offset >= e.size) continue;
      out.push_back({offset, std::min<uint64_t>(length, e.size - offset), load<uint64_t>(h + 16)});
    }
    if (!out.empty()) return out;
  }
  if (e.size > 32 && load<uint32_t>(d) == 0x4C694D45) {
    format = "lime";
    for (size_t at = 0; at + 32 < e.size && load<uint32_t>(d + at) == 0x4C694D45;) {
      uint64_t first = load<uint64_t>(d + at + 8), last = load<uint64_t>(d + at + 16);
      if (last < first) break;
      size_t length = std::min<uint64_t>(last - first, e.size - at - 33) + 1;
      out.push_back({at + 32, length, first});
      at += 32 + length;
    }
    return out;
  }
  format = "raw";
  return {{0, e.size, 0}};
}

// The heads of all pages that look like random data, searchable by their first eight bytes.
struct PageIndex {
  const Evidence& e;
  vector<std::pair<uint64_t, uint64_t>> heads;  // (first eight bytes, file offset)
  vector<uint64_t> filter = vector<uint64_t>(1 << 21);
  uint64_t pages = 0;

  PageIndex(const Evidence& evidence, const vector<Range>& ranges) : e(evidence) {
    for (auto& r : ranges) {
      size_t skip = (kPage - r.address % kPage) % kPage;
      for (size_t at = skip; at + kPage <= r.length; at += kPage) {
        const uint8_t* p = e.data + r.offset + at;
        pages++;
        if (distinct_bytes(p, kLine) < 40) continue;
        uint64_t head = load<uint64_t>(p);
        heads.push_back({head, r.offset + at});
        filter[head >> 6 & (filter.size() - 1)] |= 1ull << (head & 63);
      }
    }
    std::sort(heads.begin(), heads.end());
  }

  template <class F>
  void match(const uint8_t* line, F&& hit) const {
    uint64_t head = load<uint64_t>(line);
    if (!(filter[head >> 6 & (filter.size() - 1)] >> (head & 63) & 1)) return;
    auto it = std::lower_bound(heads.begin(), heads.end(), std::make_pair(head, uint64_t{0}));
    for (; it != heads.end() && it->first == head; ++it)
      if (!memcmp(e.data + it->second, line, kLine)) hit(it->second);
  }
};

struct Hits {
  uint64_t pages = 0, first = UINT64_MAX, last = 0;
  void add(uint64_t offset) {
    pages++;
    first = std::min(first, offset);
    last = std::max(last, offset);
  }
  string json() const {
    if (!pages) return "null";
    return "{\"pages\":" + std::to_string(pages) + ",\"first_offset\":" + std::to_string(first) +
           ",\"last_offset\":" + std::to_string(last) + "}";
  }
};

void items(randomx_cache* cache, uint64_t start, uint64_t count, uint8_t* out) {
  cache->datasetInit(cache, out, static_cast<uint32_t>(start), static_cast<uint32_t>(start + count));
}

Hits find_cache(const PageIndex& index, randomx_cache* cache) {
  Hits hits;
  for (size_t at = 0; at < randomx::CacheSize; at += kLine)
    index.match(cache->memory + at, [&](uint64_t offset) { hits.add(offset); });
  return hits;
}

// A page of dataset holds 64 neighbouring items. The sample makes whole pages spread evenly over the
// dataset, which works however the dataset is aligned; a hit, or depth "full", then makes the first
// item of every page.
Hits find_dataset(const PageIndex& index, randomx_cache* cache, bool full) {
  constexpr uint64_t kSample = 2048;
  const uint64_t pages = randomx_dataset_item_count() / kItemsPerPage;
  vector<uint8_t> buffer(kPage);
  int64_t shift = -1;
  for (uint64_t i = 0; i < kSample && shift < 0; i++) {
    items(cache, i * pages / kSample * kItemsPerPage, kItemsPerPage, buffer.data());
    for (size_t k = 0; k < kItemsPerPage; k++)
      index.match(buffer.data() + k * kLine, [&](uint64_t) { shift = static_cast<int64_t>(k); });
  }
  Hits hits;
  if (shift < 0 && !full) return hits;
  if (shift < 0) shift = 0;
  for (uint64_t i = 0; i < pages; i++) {
    items(cache, i * kItemsPerPage + static_cast<uint64_t>(shift), 1, buffer.data());
    index.match(buffer.data(), [&](uint64_t offset) { hits.add(offset); });
  }
  return hits;
}

randomx_cache* new_cache() {
  auto* cache = randomx_alloc_cache(randomx_get_flags());
  if (!cache) throw std::runtime_error("cannot allocate 256 MiB for a RandomX cache");
  return cache;
}

int residue(const Evidence& e, const vector<Seed>& seeds, unsigned threads, bool full) {
  string format;
  auto ranges = memory_ranges(e, format);
  PageIndex index(e, ranges);
  printf("{\"event\":\"indexed\",\"format\":\"%s\",\"pages\":%lu,\"random_pages\":%zu}\n",
         format.c_str(), index.pages, index.heads.size());
  std::atomic<size_t> next{0};
  std::mutex out;
  vector<randomx_cache*> caches;
  for (unsigned t = 0; t < threads; t++) caches.push_back(new_cache());
  vector<std::thread> workers;
  for (auto* cache : caches)
    workers.emplace_back([&, cache] {
      for (size_t i; !index.heads.empty() && (i = next++) < seeds.size();) {
        randomx_init_cache(cache, seeds[i].hash, 32);
        Hits in_cache = find_cache(index, cache), in_dataset = find_dataset(index, cache, full);
        std::lock_guard<std::mutex> hold(out);
        printf("{\"event\":\"tried\",\"height\":%lu,\"cache\":%s,\"dataset\":%s}\n", seeds[i].height,
               in_cache.json().c_str(), in_dataset.json().c_str());
        fflush(stdout);
      }
    });
  for (auto& w : workers) w.join();
  puts("{\"event\":\"end\"}");
  return 0;
}

// ---- hash -----------------------------------------------------------------------------------

int hash() {
  auto* cache = new_cache();
  randomx_vm* vm = nullptr;
  string current, seed, blob;
  while (std::cin >> seed >> blob) {
    if (seed != current) {
      auto key = unhex(seed);
      randomx_init_cache(cache, key.data(), key.size());
      if (vm) randomx_vm_set_cache(vm, cache);
      else vm = randomx_create_vm(randomx_get_flags(), cache, nullptr);
      if (!vm) throw std::runtime_error("cannot create a RandomX machine");
      current = seed;
    }
    auto input = unhex(blob);
    uint8_t result[RANDOMX_HASH_SIZE];
    randomx_calculate_hash(vm, input.data(), input.size(), result);
    puts(to_hex(result, sizeof result).c_str());
  }
  return 0;
}

}  // namespace

int main(int argc, char** argv) try {
  string mode = argc > 1 ? argv[1] : "";
  setvbuf(stdout, nullptr, _IOLBF, 0);
  if (mode == "hash" && argc == 2) return hash();
  if (mode == "carve" && argc == 4) {
    Evidence e(argv[2]);
    return carve(e, read_seeds(), static_cast<unsigned>(std::stoul(argv[3])));
  }
  if (mode == "residue" && argc == 5) {
    Evidence e(argv[2]);
    return residue(e, read_seeds(), static_cast<unsigned>(std::stoul(argv[3])), !strcmp(argv[4], "full"));
  }
  throw std::runtime_error("unknown mode");
} catch (const std::exception& err) {
  fprintf(stderr, "%s\n", err.what());
  return 1;
}
