
#include "zipios-config.h"

#include <algorithm>
#include <vector>
#include <ctime>
#include "meta-iostreams.h"

#include <zlib.h>

#include "zipheadio.h"
#include "zipoutputstreambuf.h"

namespace zipios {

using std::ios ;
using std::cerr ;
using std::endl ;
using std::min ;
using std::vector ;

ZipOutputStreambuf::ZipOutputStreambuf( streambuf *outbuf, bool del_outbuf ) 
  : DeflateOutputStreambuf( outbuf, false, del_outbuf ),
    _open_entry( false    ),
    _open      ( true     ),
    _method    ( DEFLATED ),
    _level     ( 6        )
{
}


// What a 32 bit field of a classic record says where it cannot say the value
static const uint32 all_ones = 0xFFFFFFFF ;


void ZipOutputStreambuf::closeEntry() {
  if ( ! _open_entry )
    return ;

  closeStream() ;

  updateEntryHeaderInfo() ;
  setEntryClosedState( ) ;
}


void ZipOutputStreambuf::close() {
  finish() ;
}


void ZipOutputStreambuf::finish() {
  if( ! _open )
    return ;
  closeEntry() ;
  ostream os( _outbuf ) ;
  _zip64 = writeCentralDirectory( _entries, _offsets, EndOfCentralDirectory( _zip_comment), os ) ;
  _open = false ;
}


ZipOutputStreambuf::~ZipOutputStreambuf() {
  finish() ;
}


void ZipOutputStreambuf::putNextEntry( const ZipCDirEntry &entry ) {
  if ( _open_entry )
    closeEntry() ;

  if ( ! init( _level ) )
    cerr << "ZipOutputStreambuf::putNextEntry(): init() failed!\n" ;

  _entries.push_back( entry ) ;
  ZipCDirEntry &ent = _entries.back() ;

  ostream os( _outbuf ) ;

  // Update entry header info
  _offsets.push_back( static_cast< unsigned long long >( std::streamoff( os.tellp() ) ) ) ;
  ent.setMethod( _method ) ;
  
  os << static_cast< ZipLocalEntry >( ent ) ;

  _open_entry = true ;
}


void ZipOutputStreambuf::putRawEntry( const ZipCDirEntry &entry, const char *data, size_t size ) {
  if ( _open_entry )
    closeEntry() ;

  _entries.push_back( entry ) ;
  ZipCDirEntry &ent = _entries.back() ;

  ostream os( _outbuf ) ;
  _offsets.push_back( static_cast< unsigned long long >( std::streamoff( os.tellp() ) ) ) ;
  if ( size >= all_ones )
    _too_large = true ;
  ent.setCompressedSize( static_cast< uint32 >( size ) ) ;
  ent.setTime( dosTimeNow() ) ;
  if ( ent.getMethod() == ZSTANDARD )
    ent.setExtractVersion( 63 ) ;
  os << static_cast< ZipLocalEntry >( ent ) ;
  os.write( data, static_cast< std::streamsize >( size ) ) ;
}


void ZipOutputStreambuf::setComment( const string &comment ) {
  _zip_comment = comment ;
}


void ZipOutputStreambuf::setLevel( int level ) {
  _level = level ;
}


void ZipOutputStreambuf::setMethod( StorageMethod method ) {
  _method = method ;
  if( method == STORED )
    setLevel( NO_COMPRESSION ) ;
  else if ( method == DEFLATED ) {
    if( _level == NO_COMPRESSION )
      setLevel( DEFAULT_COMPRESSION ) ; 
  } else 
    throw FCollException( "Specified compression method not supported" ) ;
}

//
// Protected and private methods
//

int ZipOutputStreambuf::overflow( int c ) {
  return DeflateOutputStreambuf::overflow( c ) ;
//    // FIXME: implement
  
//    cout << "ZipOutputStreambuf::overflow() not implemented yet!\n" ;
//    return EOF ;
}



int ZipOutputStreambuf::sync() {
  return DeflateOutputStreambuf::sync() ;
//    // FIXME: implement
//    cout << "ZipOutputStreambuf::sync() not implemented yet!\n" ;
//    return EOF ;
}



void ZipOutputStreambuf::setEntryClosedState() {
  _open_entry = false ;
  // FIXME: update put pointers to trigger overflow on write. overflow
  // should then return EOF while _open_entry is false.
}


void ZipOutputStreambuf::updateEntryHeaderInfo() {
  if ( ! _open_entry )
    return ;

  ostream os( _outbuf ) ;
  const std::streampos curr_pos = os.tellp() ;
  const std::streamoff header_pos = static_cast< std::streamoff >( _offsets.back() ) ;
  
  // update fields in _entries.back()
  ZipCDirEntry &entry = _entries.back() ;
  const std::streamoff compressed =
    std::streamoff( curr_pos ) - header_pos - entry.getLocalHeaderSize() ;
  if ( header_pos < 0 || compressed < 0 )
    return ; // what it is written to did not take it all, not even the header
  if ( compressed >= static_cast< std::streamoff >( all_ones ) || getCount64() >= all_ones )
    _too_large = true ;
  entry.setSize( getCount() ) ;
  entry.setCrc( getCrc32() ) ;
  entry.setCompressedSize( static_cast< uint32 >( compressed ) ) ;

  entry.setTime( dosTimeNow() );

  // write ZipLocalEntry header to header position
  os.seekp( header_pos ) ;
  os << static_cast< ZipLocalEntry >( entry ) ;
  os.seekp( curr_pos ) ;
}


int ZipOutputStreambuf::dosTimeNow() {
  // Mark Donszelmann: added current date and time
  time_t ltime;
  time( &ltime );
  struct tm *now;
  now = localtime( &ltime );
  return (now->tm_year - 80) << 25 | (now->tm_mon + 1) << 21 | now->tm_mday << 16 |
         now->tm_hour << 11 | now->tm_min << 5 | now->tm_sec >> 1;
}


bool ZipOutputStreambuf::writeCentralDirectory( const vector< ZipCDirEntry > &entries, 
						const vector< unsigned long long > &offsets,
						EndOfCentralDirectory eocd, 
						ostream &os ) {
  const unsigned long long cdir_start =
    static_cast< unsigned long long >( std::streamoff( os.tellp() ) ) ;
  unsigned long long cdir_size = 0 ;

  for ( size_t i = 0 ; i < entries.size() ; ++i ) {
    ZipCDirEntry entry( entries[ i ] ) ;
    if ( offsets[ i ] < all_ones )
      entry.setLocalHeaderOffset( static_cast< uint32 >( offsets[ i ] ) ) ;
    else {
      // The zip64 extra field has it: id 1, eight bytes of data
      vector< unsigned char > extra( entry.getExtra() ) ;
      extra.push_back( 1 ) ;
      extra.push_back( 0 ) ;
      extra.push_back( 8 ) ;
      extra.push_back( 0 ) ;
      for ( int shift = 0 ; shift < 64 ; shift += 8 )
        extra.push_back( static_cast< unsigned char >( offsets[ i ] >> shift ) ) ;
      entry.setLocalHeaderOffset( all_ones ) ;
      entry.setExtra( extra ) ;
      entry.setExtractVersion( 45 ) ;
    }
    os << entry ;
    cdir_size += entry.getCDirHeaderSize() ;
  }

  const unsigned long long count = entries.size() ;
  const bool zip64 = cdir_start >= all_ones || cdir_size >= all_ones || count >= 0xFFFF ;
  if ( zip64 ) {
    auto write64 = [ &os ]( unsigned long long value ) {
      writeUint32( static_cast< uint32 >( value ), os ) ;
      writeUint32( static_cast< uint32 >( value >> 32 ), os ) ;
    } ;
    const unsigned long long at = cdir_start + cdir_size ;
    // the zip64 end of central directory record
    writeUint32( 0x06064b50, os ) ;
    write64( 44 ) ;                 // what follows of it
    writeUint16( 45, os ) ;         // written by, and needed to read
    writeUint16( 45, os ) ;
    writeUint32( 0, os ) ;          // this disk, and the directory's
    writeUint32( 0, os ) ;
    write64( count ) ;
    write64( count ) ;
    write64( cdir_size ) ;
    write64( cdir_start ) ;
    // and its locator
    writeUint32( 0x07064b50, os ) ;
    writeUint32( 0, os ) ;
    write64( at ) ;
    writeUint32( 1, os ) ;
  }
  // What the classic record cannot say is all ones in it
  eocd.setOffset( static_cast< uint32 >( cdir_start < all_ones ? cdir_start : all_ones ) ) ;
  eocd.setCDirSize( static_cast< uint32 >( cdir_size < all_ones ? cdir_size : all_ones ) ) ;
  eocd.setTotalCount( static_cast< uint16 >( count < 0xFFFF ? count : 0xFFFF ) ) ;
  os << eocd ;
  return zip64 ;
}

} // namespace

/** \file
    Implementation of ZipOutputStreambuf.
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
