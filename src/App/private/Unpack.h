// SPDX-License-Identifier: LGPL-2.1-or-later

#pragma once

#include <algorithm>
#include <cstdint>
#include <memory>
#include <string>

#ifdef FC_HAVE_ZSTD
# include <zstd.h>
#endif

namespace App
{

/** Makes the next room for what is unpacked: as much again as there is, at most
 * what the file says it comes to. That is a number out of a file too, and a few
 * bytes said to be four gigabytes asked for them at once (register 1369). A size of
 * the usual kind is made room for in one.
 */
inline std::size_t nextRoom(std::size_t have, std::uint64_t size)
{
    constexpr std::uint64_t first = std::uint64_t(64) << 20U;
    return static_cast<std::size_t>(
        std::min<std::uint64_t>(size, std::max<std::uint64_t>(first, 2 * std::uint64_t(have))));
}

#ifdef FC_HAVE_ZSTD
/** Unpacks what zstd packed into \a bytes, which are at most \a size, the size the
 * file says. \a base: what it was packed against, null for nothing. False, and
 * \a bytes empty, where it cannot be read or is more than that.
 */
inline bool unpackZstd(const std::string& packed, std::uint64_t size, std::string& bytes,
                       const std::string* base = nullptr)
{
    bytes.clear();
    const std::unique_ptr<ZSTD_DCtx, size_t (*)(ZSTD_DCtx*)> context(ZSTD_createDCtx(),
                                                                     ZSTD_freeDCtx);
    if (!context) {
        return false;
    }
    if (base) {
        ZSTD_DCtx_setParameter(context.get(), ZSTD_d_windowLogMax,
                               ZSTD_dParam_getBounds(ZSTD_d_windowLogMax).upperBound);
        if (ZSTD_isError(ZSTD_DCtx_refPrefix(context.get(), base->data(), base->size()))) {
            return false;
        }
    }
    bytes.resize(nextRoom(0, size));
    if (bytes.size() == size) {
        const size_t got = ZSTD_decompressDCtx(context.get(), bytes.data(), bytes.size(),
                                               packed.data(), packed.size());
        bytes.resize(ZSTD_isError(got) ? 0 : got);
        return !ZSTD_isError(got);
    }
    ZSTD_inBuffer in {packed.data(), packed.size(), 0};
    std::size_t have = 0;
    size_t left = 1;
    while (left != 0) {
        if (have == bytes.size()) {
            if (have == size) {
                break;
            }
            bytes.resize(nextRoom(have, size));
        }
        ZSTD_outBuffer out {bytes.data() + have, bytes.size() - have, 0};
        const std::size_t was = in.pos;
        left = ZSTD_decompressStream(context.get(), &out, &in);
        have += out.pos;
        if (ZSTD_isError(left) || (left != 0 && out.pos == 0 && in.pos == was)) {
            break;
        }
    }
    bytes.resize(left == 0 ? have : 0);
    return left == 0;
}
#endif

}  // namespace App
