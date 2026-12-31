
#include "zipios-config.h"

#include <algorithm>
#include "meta-iostreams.h"

#include <zlib.h>
#ifdef FC_HAVE_ZSTD
#include <zstd.h>
#endif

#include "zipinputstreambuf.h"
#include "zipios_common.h"

namespace zipios {

using std::ios ;
using std::cerr ;
using std::endl ;

ZipInputStreambuf::ZipInputStreambuf( streambuf *inbuf, std::streamoff s_pos, bool del_inbuf ) 
  : InflateInputStreambuf( inbuf, s_pos, del_inbuf ),
    _stated( false ),
    _stated_crc( 0 ),
    _stated_size( 0 ),
    _packed( 0 ),
    _got_crc( 0 ),
    _got_size( 0 ),
    _at_end( false ),
    _damaged( false ),
    _open_entry( false                   ),
    _data_start( 0 ),
    _remain( 0 ),
    _zstd( nullptr ),
    _zin_pos( 0 ),
    _zin_len( 0 )
{
  ConstEntryPointer entry = getNextEntry() ;

  if ( ! entry->isValid() ) {
    ; // FIXME: throw something?
  }
}

void ZipInputStreambuf::closeEntry() {
  if ( ! _open_entry )
    return ;
  
  // check if we're positioned correctly, otherwise position us correctly
  const std::streamoff position = _inbuf->pubseekoff(0, ios::cur, 
				    ios::in);
  if ( position != _data_start + static_cast< std::streamoff >( _packed ) )
    _inbuf->pubseekoff(_data_start + static_cast< std::streamoff >( _packed ), 
		       ios::beg, ios::in) ;

}

void ZipInputStreambuf::close() {
}

namespace {

const uint32 all_ones = 0xFFFFFFFFu ;

/** The sizes an entry's header says. Of one written with 64 bits they are in
    its extra field, id 1, and all ones in their own places. */
void statedSizes( const ZipLocalEntry &entry, unsigned long long &size,
		  unsigned long long &packed ) {
  size = entry.getSize() ;
  packed = entry.getCompressedSize() ;
  if ( size != all_ones && packed != all_ones )
    return ;
  const vector< unsigned char > extra = entry.getExtra() ;
  for ( size_t at = 0 ; at + 4 <= extra.size() ; ) {
    const size_t length = extra[ at + 2 ] | ( extra[ at + 3 ] << 8 ) ;
    const size_t end = at + 4 + length ;
    if ( end > extra.size() )
      return ;
    if ( extra[ at ] == 1 && extra[ at + 1 ] == 0 ) {
      size_t from = at + 4 ;
      unsigned long long *const values[] = { &size, &packed } ;
      for ( unsigned long long *value : values ) {
	if ( *value != all_ones || from + 8 > end )
	  continue ;
	*value = 0 ;
	for ( int i = 7 ; i >= 0 ; --i )
	  *value = ( *value << 8 ) | extra[ from + i ] ;
	from += 8 ;
      }
      return ;
    }
    at = end ;
  }
}

/** Whether the next record of the archive stands where it is at, which stays */
bool isRecordNext( streambuf &archive ) {
  const std::streamoff at = archive.pubseekoff( 0, ios::cur, ios::in ) ;
  char sign[ 4 ] = {} ;
  const std::streamsize got = archive.sgetn( sign, 4 ) ;
  archive.pubseekoff( at, ios::beg, ios::in ) ;
  // An entry, the archive's list, its end, with 64 bits, what is signed
  static const char *const signs[] =
    { "\3\4", "\1\2", "\5\6", "\6\6", "\6\7", "\6\10" } ;
  if ( got == 4 && sign[ 0 ] == 'P' && sign[ 1 ] == 'K' )
    for ( const char *known : signs )
      if ( sign[ 2 ] == known[ 0 ] && sign[ 3 ] == known[ 1 ] )
	return true ;
  return false ;
}

} // namespace


ConstEntryPointer ZipInputStreambuf::getNextEntry() {
  if ( _open_entry )
    closeEntry() ;

  // read the zip local header
  istream is( _inbuf ) ; // istream does not destroy the streambuf.
  is.exceptions(istream::eofbit | istream::failbit | istream::badbit);
  is >> _curr_entry ;
  _got_crc = crc32( 0, Z_NULL, 0 ) ;
  _got_size = 0 ;
  _at_end = _damaged = false ;
  // Not stated: written by what could not go back to say it, and marked as such.
  // Any other entry is as long as its header says
  _stated = false ;
  _packed = 0 ;
  if ( _curr_entry.isValid() ) {
    statedSizes( _curr_entry, _stated_size, _packed ) ;
    _stated_crc = _curr_entry.getCrc() ;
    _stated = _stated_crc != 0 || _stated_size != 0
      || ! _curr_entry.trailingDataDescriptor() ;
  }
  if ( _curr_entry.isValid() ) {
    _data_start = _inbuf->pubseekoff(0, ios::cur,
				     ios::in);
    if ( _curr_entry.getMethod() == DEFLATED ) {
      _open_entry = true ;
      reset() ; // reset inflatestream data structures
//        cerr << "deflated" << endl ;
    } else if ( _curr_entry.getMethod() == STORED ) {
      _open_entry = true ;
      _remain = static_cast< long long >( _stated_size ) ;
      // Force underflow on first read:
      setg( &( _outvec[ 0 ] ),
	    &( _outvec[ 0 ] ) + _outvecsize,
	    &( _outvec[ 0 ] ) + _outvecsize ) ;
//        cerr << "stored" << endl ;
    } else if ( _curr_entry.getMethod() == ZSTANDARD ) {
#ifdef FC_HAVE_ZSTD
      // The blob pack store's members (docs/FileBlobsManager.md sec 15.7).
      if ( ! _zstd )
        _zstd = ZSTD_createDStream() ;
      ZSTD_DCtx_reset( static_cast< ZSTD_DStream * >( _zstd ), ZSTD_reset_session_only ) ;
      _zin.resize( _outvecsize ) ;
      _zin_pos = _zin_len = 0 ;
      _remain = static_cast< long long >( _packed ) ;
      _open_entry = true ;
      setg( &( _outvec[ 0 ] ),
	    &( _outvec[ 0 ] ) + _outvecsize,
	    &( _outvec[ 0 ] ) + _outvecsize ) ;
#else
      _open_entry = false ;
      throw FCollException( "Zstandard entry, and this build has no zstd" ) ;
#endif
    } else {
      _open_entry = false ; // Unsupported compression format.
      throw FCollException( "Unsupported compression format" ) ;
    }
  } else {
    _open_entry = false ;
  }

  if ( _open_entry && ! _stated ) {
    // Its length is written after it: it is read where the archive's list has
    // it, see expect(). The first of an archive is for the caller to refuse
    // where not: isLengthUnknown()
    _damaged = true ;
  }
  else if ( _open_entry && _stated_size == 0 && _stated_crc == 0 && _packed == 0 ) {
    // Empty, with the next record right behind it. Else of a save that ended
    // before it was: the sizes are written last, and no archive ends here
    _at_end = isRecordNext( *_inbuf ) ;
    _damaged = ! _at_end ;
  }

  return new ZipLocalEntry( _curr_entry ) ;
}


ZipInputStreambuf::~ZipInputStreambuf() {
#ifdef FC_HAVE_ZSTD
  if ( _zstd )
    ZSTD_freeDStream( static_cast< ZSTD_DStream * >( _zstd ) ) ;
#endif
}


void ZipInputStreambuf::expect( uint32 crc, unsigned long long size,
				unsigned long long packed ) {
  _stated = true ;
  _stated_crc = crc ;
  _stated_size = size ;
  _packed = packed ;
  if ( _got_size == 0 ) {
    _at_end = _damaged = false ; // by its own header alone
    if ( _curr_entry.getMethod() != DEFLATED )
      _remain = static_cast< long long >( packed ) ;
  }
}


bool ZipInputStreambuf::readWhole() {
  if ( ! _open_entry )
    return false ;
  try {
    while ( ! _at_end && ! _damaged ) {
      setg( eback(), egptr(), egptr() ) ;
      underflow() ;
    }
  }
  catch ( const std::exception & ) {
    _damaged = true ;
  }
  if ( _damaged )
    return false ;
  return ! _stated
      || ( _got_crc == _stated_crc && _got_size == _stated_size ) ;
}


bool ZipInputStreambuf::readStored( std::string &data ) {
  data.clear() ;
  // Without its length nobody knows where it ends
  if ( ! _open_entry || ! _stated )
    return false ;
  const std::streamoff length = static_cast< std::streamoff >( _packed ) ;
  const std::streamoff end = _inbuf->pubseekoff( 0, ios::end, ios::in ) ;
  if ( end < _data_start + length
       || _inbuf->pubseekoff( _data_start, ios::beg, ios::in ) != _data_start )
    return false ;
  data.resize( static_cast< size_t >( length ) ) ;
  const bool whole = _inbuf->sgetn( &data[ 0 ], length ) == length ;
  // It cannot be gone on with
  setg( eback(), egptr(), egptr() ) ;
  _damaged = true ;
  return whole ;
}


int ZipInputStreambuf::underflow() {
  if ( gptr() < egptr() )
    return static_cast< unsigned char >( *gptr() ) ;
  if ( _at_end || _damaged )
    return EOF ;
  int res ;
  try {
    res = fillBuffer() ;
  }
  catch ( const std::exception & ) {
    _damaged = true ;
    throw ;
  }
  if ( res == EOF ) {
    _at_end = true ;
    return EOF ;
  }
  const size_t got = static_cast< size_t >( egptr() - gptr() ) ;
  _got_crc = crc32( _got_crc, reinterpret_cast< const Bytef * >( gptr() ), static_cast< uInt >( got ) ) ;
  _got_size += got ;
  // Not past what the archive says there is, however much would come
  if ( _stated && _got_size > _stated_size ) {
    _damaged = true ;
    setg( eback(), egptr(), egptr() ) ;
    return EOF ;
  }
  return res ;
}


int ZipInputStreambuf::fillBuffer() {
  if ( ! _open_entry )
    return EOF ; // traits_type::eof() 
  if ( _curr_entry.getMethod() == DEFLATED )
    return InflateInputStreambuf::underflow() ;
  if ( _curr_entry.getMethod() == ZSTANDARD )
    return zstdUnderflow() ;

  // Ok, we're are stored, so we handle it ourselves.
  int num_b = static_cast< int >( min( _remain, static_cast< long long >( _outvecsize ) ) ) ;
  int g = _inbuf->sgetn( &(_outvec[ 0 ] ) , num_b ) ;
  setg( &( _outvec[ 0 ] ),
	&( _outvec[ 0 ] ),
	&( _outvec[ 0 ] ) + g ) ;
  _remain -= g ;
  if ( g > 0 )
    return static_cast< unsigned char >( *gptr() ) ;
  else
    return EOF ; // traits_type::eof() 
}


int ZipInputStreambuf::zstdUnderflow() {
#ifdef FC_HAVE_ZSTD
  if ( gptr() < egptr() )
    return static_cast< unsigned char >( *gptr() ) ;
  ZSTD_DStream *stream = static_cast< ZSTD_DStream * >( _zstd ) ;
  for ( ;; ) {
    if ( _zin_pos == _zin_len && _remain > 0 ) {
      int want = static_cast< int >( min( _remain, static_cast< long long >( _zin.size() ) ) ) ;
      int got = _inbuf->sgetn( &( _zin[ 0 ] ), want ) ;
      if ( got <= 0 )
        return EOF ;
      _remain -= got ;
      _zin_pos = 0 ;
      _zin_len = got ;
    }
    ZSTD_inBuffer in = { _zin.data(), _zin_len, _zin_pos } ;
    ZSTD_outBuffer out = { &( _outvec[ 0 ] ), static_cast< size_t >( _outvecsize ), 0 } ;
    size_t result = ZSTD_decompressStream( stream, &out, &in ) ;
    _zin_pos = in.pos ;
    if ( ZSTD_isError( result ) )
      throw FCollException( "Corrupt Zstandard entry" ) ;
    if ( out.pos > 0 ) {
      setg( &( _outvec[ 0 ] ), &( _outvec[ 0 ] ), &( _outvec[ 0 ] ) + out.pos ) ;
      return static_cast< unsigned char >( *gptr() ) ;
    }
    // Nothing came out of input that is all used: the entry is done.
    if ( _zin_pos == _zin_len && _remain == 0 )
      return EOF ;
  }
#else
  return EOF ;
#endif
}

// FIXME: We need to check somew
//  
//    // gp_bitfield bit 3 is one, if the length of the zip entry
//    // is stored in a trailer.
//    if ( is->good  && ( _curr_entry.gp_bitfield & 4 ) != 1 )
//      return true ;
//    else {
//      is->clear() ;
//      return false ;
//    }


} // namespace

/** \file
    Implementation of ZipInputStreambuf.
*/

/*
  Zipios++ - a small C++ library that provides easy access to .zip files.
  Copyright (C) 2000  Thomas Søndergaard
  
  This library is free software; you can redistribute it and/or
  modify it under the terms of the GNU Lesser General Public
  License as published by the Free Software Foundation; either
  version 2 of the License, or (at your option) any later version.
  
  This library is distributed in the hope that it will be useful,
  but WITHOUT ANY WARRANTY; without even the implied warranty of
  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
  Lesser General Public License for more details.
  
  You should have received a copy of the GNU Lesser General Public
  License along with this library; if not, write to the Free Software
  Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA 02111-1307  USA
*/
