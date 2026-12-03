"""Schema-2 separate fMP4/WebM tracks, including multiple audio tracks, complete SRT and mixed pairs; no downloader changes."""
from __future__ import annotations
import copy
import threading
from .progressive_client import ProgressiveClient, ApiError
from .progressive_schema import unsigned64


def counter(value):
    if not isinstance(value,str) or not value or len(value)>20 or not value.isascii() or not value.isdecimal():
        raise ValueError('Expected a canonical uint64 string')
    number=int(value)
    if unsigned64(number,positive=True)!=value:raise ValueError('Expected a canonical positive uint64 string')
    return number


class V2PreviewSession:
    def __init__(self,client: ProgressiveClient,directory: str,*,title: str='',activate: bool=False,replace: bool=False):
        self.client=client;self.directory=directory;self.title=title;self.activate=activate;self.replace=replace
        self.lock=threading.RLock();self.last=None;self.reader_id=None;self.started=False;self.closed=False;self.uncertain=False;self.receipt=None
        caps=client.request(dict(version=1,action='capabilities'))
        self.segments_supported=caps.get('schema2Playback',{}).get('segmentedPlayback',{}).get('mode')=='segmented-fmp4-h264-aac-lc'
        self.segment_profiles=set(caps.get('schema2Playback',{}).get('segmentedPlayback',{}).get('profiles',[]))
        self.catalog_supported=caps.get('schema2Playback',{}).get('segmentedPlayback',{}).get('catalog',{}).get('mode')=='paged-fmp4-v1'
        webm=caps.get('schema2Playback',{}).get('segmentedPlayback',{}).get('webm',{})
        self.webm_segments_supported=webm.get('mode')=='segmented-webm-vp9-opus'
        self.webm_segment_profiles=set(webm.get('profiles',[]))
        self.webm_catalog_supported=webm.get('catalog',{}).get('mode')=='paged-webm-v1'
        ts=caps.get('schema2Playback',{}).get('segmentedPlayback',{}).get('mpegts',{})
        self.growing_ts_codecs=None
        self.ts_segments_supported=ts.get('mode')=='segmented-mpegts-h264-aac-lc'
        self.ts_catalog_supported=ts.get('catalog',{}).get('mode')=='paged-mpegts-v1'
        mux=ts.get('muxed',{})
        self.mux_ts_supported=mux.get('mode')=='segmented-muxed-mpegts-h264-aac-lc'
        self.mux_ts_catalog_supported=mux.get('catalog',{}).get('mode')=='paged-muxed-mpegts-v1'
        self.growing_ts_supported=ts.get('growing',{}).get('mode')=='growing-muxed-mpegts-h264-aac-lc'
        mp4_opus=caps.get('schema2Playback',{}).get('muxedPlayback',{}).get('fmp4',{}).get('opus',{})
        self.muxed_mp4_opus_modes=set(mp4_opus.get('profiles',[])) if mp4_opus.get('mode')=='growing-muxed-fmp4-opus' else set()
        self.muxed_vp9_mp4_supported=caps.get('schema2Playback',{}).get('muxedPlayback',{}).get('fmp4',{}).get('vp9',{}).get('mode')=='growing-muxed-fmp4-vp9-aac-lc'
        self.muxed_av1_mp4_supported=caps.get('schema2Playback',{}).get('muxedPlayback',{}).get('fmp4',{}).get('av1',{}).get('mode')=='growing-muxed-fmp4-av1-aac-lc'
        self.muxed_hevc_mp4_supported=caps.get('schema2Playback',{}).get('muxedPlayback',{}).get('fmp4',{}).get('hevc',{}).get('mode')=='growing-muxed-fmp4-hevc-aac-lc'
        tail_mp4=caps.get('schema2Playback',{}).get('muxedPlayback',{}).get('mp4',{}).get('tailIndex',{})
        self.indexed_mov=None
        self.indexed_matroska=None
        self.standalone=caps.get('schema2Playback',{}).get('standalone',{})
        self.standalone_webm=self.standalone.get('webm',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_webm_video=self.standalone.get('webmVideo',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_mp3_gapless=self.standalone.get('mp3Gapless',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_mp3_indexed=self.standalone.get('mp3Indexed',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_mp3=self.standalone.get('mp3',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_eac3=self.standalone.get('eac3',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_ac3=self.standalone.get('ac3',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_ogg_vorbis=self.standalone.get('oggVorbis',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_ogg_opus=self.standalone.get('oggOpus',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_rf16=self.standalone.get('rf64Pcm16',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_rf24=self.standalone.get('rf64Pcm24',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_wav_ext24=self.standalone.get('wavExtensible24',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_wav24=self.standalone.get('wavPcm24',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_wav=self.standalone.get('wav',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_adts=self.standalone.get('adts',{}) if isinstance(self.standalone,dict) else {}
        self.standalone_raw_flac=self.standalone.get('rawFlac',{}) if isinstance(self.standalone,dict) else {}
        self.tail_mp4_supported=(isinstance(tail_mp4,dict) and type(tail_mp4.get('version')) is int and tail_mp4.get('version')==1
            and tail_mp4.get('mode')=='tail-moov-mp4-v1' and tail_mp4.get('containerHint')=='mp4-tail'
            and tail_mp4.get('playbackMode')=='growing-tail-mp4-h264-aac-lc')
        self.indexed_mp4_supported=caps.get('schema2Playback',{}).get('muxedPlayback',{}).get('mp4',{}).get('mode')=='growing-muxed-mp4-h264-aac-lc'
        self.muxed_mp4_supported=caps.get('schema2Playback',{}).get('muxedPlayback',{}).get('fmp4',{}).get('mode')=='growing-muxed-fmp4-h264-aac-lc'
        self.muxed_webm_supported=caps.get('schema2Playback',{}).get('muxedPlayback',{}).get('webm',{}).get('mode')=='growing-muxed-webm-vp9-opus'
        self.muxed_webm_av1_supported=caps.get('schema2Playback',{}).get('muxedPlayback',{}).get('webm',{}).get('av1',{}).get('mode')=='growing-muxed-webm-av1-opus'
        self.muxed_webm_vp8_supported=caps.get('schema2Playback',{}).get('muxedPlayback',{}).get('webm',{}).get('vp8',{}).get('mode')=='growing-muxed-webm-vp8-opus'
        vorbis=caps.get('schema2Playback',{}).get('muxedPlayback',{}).get('webm',{}).get('vorbis',{})
        self.muxed_vorbis_modes=set(vorbis.get('profiles',[])) if vorbis.get('mode')=='growing-muxed-webm-vorbis' else set()
        self.integrity_index=caps.get('schema2Playback',{}).get('integrity',{}).get('externalIndex',{})
        self.integrity_supported=caps.get('schema2Playback',{}).get('integrity',{}).get('algorithm')=='sha256'
        self.cover_isolation=caps.get('schema2Playback',{}).get('coverMetadataOnly') is True
        if 2 not in caps.get('playbackSchemaVersions',[]) or caps.get('schema2Playback',{}).get('mode')!='separate-fmp4-h264-aac-lc' or caps.get('readerLeaseProtocol')!=1:
            raise RuntimeError('Player lacks the bounded schema-2 media profile; update the player')

    def _command(self,action,**fields):
        return self.client.command(action,self.last['sessionId'],readerId=self.reader_id,**fields)

    def publish(self,snapshot: dict):
        with self.lock:
            if self.closed:raise RuntimeError('Preview was detached; create a new V2PreviewSession')
            current=copy.deepcopy(snapshot);counter(current['generation']);revision=counter(current['revision'])
            cover_id=current.get('metadata',{}).get('coverResourceId')
            if cover_id:
                if not self.cover_isolation:
                    raise RuntimeError('Player lacks optional cover isolation; update the player')
                for track in current.get('tracks',[]):
                    source=track.get('source',{})
                    referenced={source.get('resourceId'),track.get('initializationResourceId')}
                    for segment in source.get('segments',[]):
                        referenced.update((segment.get('resourceId'),segment.get('initializationResourceId')))
                    if cover_id in referenced:
                        raise RuntimeError('A cover cannot also be a media or subtitle resource')
            indexed=[r for r in current.get('resources',[]) if (not cover_id or r.get('id')!=cover_id) and 'index' in r.get('integrity',{})]
            if indexed:
                cap=self.integrity_index
                if not isinstance(cap,dict) or type(cap.get('version')) is not int or cap.get('version')!=1 or cap.get('format')!='sha256-blocks-le-v1' or any(t.get('containerHint') not in cap.get('playbackContainers',[]) for t in current.get('tracks',[])):
                    raise RuntimeError('Player lacks the verified external integrity index profile')
            segment_tracks=[t for t in current.get('tracks',[]) if 'segments' in t.get('source',{})]
            webm_segments=any(t.get('containerHint')=='webm' for t in segment_tracks)
            ts_segments=any(t.get('containerHint')=='mpegts' for t in segment_tracks)
            mux_ts_segments=any(t.get('containerHint')=='mpegts-muxed' for t in segment_tracks)
            growing_ts=any(t.get('containerHint')=='mpegts-growing' for t in current.get('tracks',[]))
            muxed_mp4=any(t.get('containerHint')=='fmp4-muxed' for t in current.get('tracks',[]))
            muxed_webm=any(t.get('containerHint')=='webm-muxed' for t in current.get('tracks',[]))
            tail_mp4=any(t.get('containerHint')=='mp4-tail' for t in current.get('tracks',[]))
            indexed_mp4=any(t.get('containerHint')=='mp4-muxed' for t in current.get('tracks',[]))
            standalone=len(current.get('tracks',[]))==1
            m4a=standalone and current['tracks'][0].get('containerHint')=='m4a'
            mov=any(t.get('containerHint')=='mov' for t in current.get('tracks',[]))
            matroska=any(t.get('containerHint')=='matroska' for t in current.get('tracks',[]))
            if matroska:
                if self.indexed_matroska is None:
                    try:
                        self.indexed_matroska=self.client.request(dict(version=1,action='indexedMatroskaCapabilities'))
                    except ApiError as error:
                        if error.code not in ('invalid_request','unknown_session'):
                            raise
                        raise RuntimeError('Player lacks indexed Matroska playback') from error
                cap=self.indexed_matroska
                tracks=current['tracks'];resources=current.get('resources',[])
                video=next((t.get('codecHint') for t in tracks if t.get('kind')=='video'),None)
                audio=next((t.get('codecHint') for t in tracks if t.get('kind')=='audio'),'video')
                profile=f'growing-matroska-{video}-{audio}'
                if (not isinstance(cap,dict) or type(cap.get('version')) is not int or cap['version']!=1
                    or cap.get('containerHint')!='matroska' or profile not in cap.get('profiles',[])
                    or cap.get('contiguousPrefix') is not True):
                    raise RuntimeError('Player lacks this indexed Matroska playback profile')
                if (len(resources)!=1 or resources[0].get('length') is None
                    or resources[0].get('integrity',{}).get('algorithm')!='sha256'
                    or 'segmentCatalog' in current or len(tracks)>2
                    or {t.get('kind') for t in tracks}!=({'video'} if standalone else {'video','audio'})
                    or any(t.get('containerHint')!='matroska' or not t.get('required')
                           or not t.get('codecHint') or 'initializationResourceId' in t
                           or t.get('source')!={'resourceId':resources[0].get('id')} for t in tracks)):
                    raise RuntimeError('Matroska requires a verified scalar resource with explicit required tracks')
            elif mov:
                if self.indexed_mov is None:
                    try:
                        self.indexed_mov=self.client.request(dict(version=1,action='indexedMovCapabilities'))
                    except ApiError as error:
                        if error.code not in ('invalid_request','unknown_session'):
                            raise
                        raise RuntimeError('Player lacks indexed MOV playback') from error
                cap=self.indexed_mov
                tracks=current['tracks'];resources=current.get('resources',[])
                profile='growing-indexed-mov-video' if standalone else 'growing-indexed-mov-aac-lc'
                if (not isinstance(cap,dict) or type(cap.get('version')) is not int or cap['version']!=1
                    or cap.get('containerHint')!='mov' or profile not in cap.get('profiles',[])):
                    raise RuntimeError('Player lacks this indexed MOV playback profile')
                if (len(resources)!=1 or resources[0].get('length') is None
                    or resources[0].get('integrity',{}).get('algorithm')!='sha256'
                    or 'segmentCatalog' in current or len(tracks)>2
                    or {t.get('kind') for t in tracks}!=({'video'} if standalone else {'video','audio'})):
                    raise RuntimeError('MOV requires a single verified scalar resource and a video track')
                for track in tracks:
                    codecs=cap.get('videoCodecs',[]) if track['kind']=='video' else [cap.get('audioCodec')]
                    if (track.get('containerHint')!='mov' or track.get('codecHint') not in codecs or not track.get('required')
                        or 'initializationResourceId' in track or track.get('source')!={'resourceId':resources[0].get('id')}):
                        raise RuntimeError('MOV requires an explicit supported codec and shared scalar tracks')
            elif m4a:
                cap=self.standalone.get('m4a',{})
                track=current['tracks'][0];resources=current.get('resources',[])
                if (not isinstance(cap,dict) or type(cap.get('version')) is not int or cap.get('version')!=1
                    or cap.get('mode')!='standalone-indexed-m4a-aac-v1'
                    or 'standalone-indexed-m4a-aac' not in cap.get('profiles',[])
                    or cap.get('exactPcmWindow') is not True):
                    raise RuntimeError('Player lacks ordinary M4A AAC playback with exact PCM trim')
                if (len(resources)!=1 or 'segmentCatalog' in current or track.get('kind')!='audio'
                    or not track.get('required') or track.get('codecHint') not in ('aac-lc','he-aac')
                    or 'initializationResourceId' in track
                    or track.get('source')!={'resourceId':resources[0].get('id')}
                    or resources[0].get('length') is None
                    or resources[0].get('integrity',{}).get('algorithm')!='sha256'):
                    raise RuntimeError('M4A requires one required scalar AAC track, known length and SHA-256')
            elif standalone and not growing_ts:
                track=current['tracks'][0];sparse_rf=track.get('containerHint') in ('rf64-sparse-pcm16','rf64-sparse-pcm24');kind=track.get('kind');codec=track.get('codecHint');webm=track.get('containerHint')=='webm';raw_flac=track.get('containerHint')=='flac';adts=track.get('containerHint')=='adts';mp3=track.get('containerHint')=='mp3';indexed_mp3=track.get('containerHint')=='mp3-indexed';gapless_mp3=track.get('containerHint')=='mp3-gapless';rf16=track.get('containerHint') in ('rf64-pcm16','rf64-sparse-pcm16');rf24=track.get('containerHint') in ('rf64-pcm24','rf64-sparse-pcm24');wav_ext24=track.get('containerHint')=='wav-extensible-pcm24';wav24=track.get('containerHint')=='wav-pcm24';wav=track.get('containerHint')=='wav';ogg_opus=track.get('containerHint')=='ogg-opus';ogg_vorbis=track.get('containerHint')=='ogg-vorbis';ac3=track.get('containerHint')=='ac3';eac3=track.get('containerHint')=='eac3'
                cap=self.standalone_rf16 if rf16 else self.standalone_rf24 if rf24 else self.standalone_wav_ext24 if wav_ext24 else self.standalone_wav24 if wav24 else self.standalone_eac3 if eac3 else self.standalone_ac3 if ac3 else self.standalone_ogg_vorbis if ogg_vorbis else self.standalone_ogg_opus if ogg_opus else self.standalone_wav if wav else self.standalone_mp3_gapless if gapless_mp3 else self.standalone_mp3_indexed if indexed_mp3 else self.standalone_mp3 if mp3 else self.standalone_adts if adts else self.standalone_raw_flac if raw_flac else (self.standalone_webm_video if kind=='video' else self.standalone_webm) if webm else self.standalone
                container='rf64-pcm16' if rf16 else 'rf64-pcm24' if rf24 else 'wav-extensible-pcm24' if wav_ext24 else 'wav-pcm24' if wav24 else 'eac3' if eac3 else 'ac3' if ac3 else 'ogg-vorbis' if ogg_vorbis else 'ogg-opus' if ogg_opus else 'wav' if wav else 'mp3-gapless' if gapless_mp3 else 'mp3-indexed' if indexed_mp3 else 'mp3' if mp3 else 'adts' if adts else 'flac' if raw_flac else 'webm' if webm else 'fmp4';mode='standalone-rf64-pcm16-v1' if rf16 else 'standalone-rf64-pcm24-v1' if rf24 else 'standalone-wav-extensible-pcm24-v1' if wav_ext24 else 'standalone-wav-pcm24-v1' if wav24 else 'standalone-eac3-v1' if eac3 else 'standalone-ac3-v1' if ac3 else 'standalone-ogg-vorbis-v1' if ogg_vorbis else 'standalone-ogg-opus-v1' if ogg_opus else 'standalone-wav-pcm16-v1' if wav else 'standalone-mp3-gapless-v1' if gapless_mp3 else 'standalone-mp3-indexed-v1' if indexed_mp3 else 'standalone-mp3-v1' if mp3 else 'standalone-adts-aac-lc-v1' if adts else 'standalone-raw-flac-v1' if raw_flac else ('standalone-webm-video-v1' if kind=='video' else 'standalone-webm-audio-v1') if webm else 'standalone-fmp4-v1'
                if sparse_rf:
                    cap=cap.get('sparsePlayback',{}) if isinstance(cap,dict) else {}
                    container=container.replace('rf64-','rf64-sparse-',1);mode=mode.replace('rf64-','rf64-sparse-',1)
                    if not isinstance(cap,dict) or cap.get('islandSeek') is not True or cap.get('knownLengthRequired') is not True:
                        raise RuntimeError('Player lacks verified sparse RF64 island playback')
                if not isinstance(cap,dict) or type(cap.get('version')) is not int or cap.get('version')!=1 or cap.get('mode')!=mode or (('standalone-rf64-sparse-pcm16' if sparse_rf else 'standalone-rf64-pcm16') if rf16 else ('standalone-rf64-sparse-pcm24' if sparse_rf else 'standalone-rf64-pcm24') if rf24 else 'standalone-wav-extensible-pcm24' if wav_ext24 else 'standalone-wav-pcm24' if wav24 else 'standalone-eac3' if eac3 else 'standalone-ac3' if ac3 else 'standalone-ogg-vorbis' if ogg_vorbis else 'standalone-ogg-opus' if ogg_opus else 'standalone-wav-pcm16' if wav else 'standalone-mp3-gapless' if gapless_mp3 else 'standalone-mp3-indexed' if indexed_mp3 else 'standalone-mp3' if mp3 else 'standalone-flac' if raw_flac else 'standalone-'+container+'-'+str(codec)) not in cap.get('profiles',[]):
                    raise RuntimeError('Player lacks the standalone '+container+' playback profile')
                if gapless_mp3 and (cap.get('timeline')!='audible-samples' or cap.get('gaplessTrim') is not True or cap.get('encoderTagCrcRequired') is not True or cap.get('pcmWindowAdapter') not in ('qt-lavfi-absolute-samples-v1','classic-directshow-mp3-window-v1')):
                    raise RuntimeError('Player lacks the verified audible-sample MP3 PCM adapter')
                if indexed_mp3 and (cap.get('timeline')!='encoded-samples' or cap.get('gaplessTrimApplied') is not False):
                    raise RuntimeError('Indexed MP3 requires the explicit encoded-sample timeline without gapless trim')
                resources=current.get('resources',[])
                if (rf16 or rf24) and not sparse_rf:
                    islands=False
                    for resource in resources:
                        end=0
                        for span in resource.get('ranges',[]):
                            at,length=int(span['offset']),int(span['length'])
                            if unsigned64(at,byte_offset=True)!=span['offset'] or unsigned64(length,byte_offset=True,positive=True)!=span['length']:
                                raise ValueError('Expected canonical confirmed byte ranges')
                            islands |= at!=end
                            end=at+length
                    if islands:
                        ranges=cap.get('outOfOrder',{})
                        if not isinstance(ranges,dict) or type(ranges.get('version')) is not int or ranges.get('version')!=1 or ranges.get('mode')!='prefix-gated-v1' or ranges.get('playback')!='confirmed-contiguous-prefix' or ranges.get('islandSeek') is not False:
                            raise RuntimeError('Player lacks verified out-of-order RF64 publication')
                if (sparse_rf and any(r.get('length') is None for r in resources) or len(resources)!=1 or 'segmentCatalog' in current or kind not in ('video','audio') or not track.get('required')
                    or (webm and codec not in (('vp8','vp9','av1') if kind=='video' else ('opus','vorbis')))
                    or (raw_flac and (kind!='audio' or codec!='flac'))
                    or (eac3 and (kind!='audio' or codec!='eac3'))
                    or (ac3 and (kind!='audio' or codec!='ac3'))
                    or (ogg_vorbis and (kind!='audio' or codec!='vorbis'))
                    or (ogg_opus and (kind!='audio' or codec!='opus'))
                    or (rf16 and (kind!='audio' or codec!='pcm-s16le'))
                    or (rf24 and (kind!='audio' or codec!='pcm-s24le'))
                    or (wav_ext24 and (kind!='audio' or codec!='pcm-s24le'))
                    or (wav24 and (kind!='audio' or codec!='pcm-s24le'))
                    or (wav and (kind!='audio' or codec!='pcm-s16le'))
                    or (adts and (kind!='audio' or codec!='aac-lc'))
                    or (mp3 and (kind!='audio' or codec!='mp3'))
                    or ((indexed_mp3 or gapless_mp3) and (kind!='audio' or codec!='mp3'))
                    or (not rf16 and not rf24 and not wav_ext24 and not wav24 and not eac3 and not ac3 and not ogg_vorbis and not ogg_opus and not wav and not webm and not raw_flac and not adts and not mp3 and not indexed_mp3 and not gapless_mp3 and codec not in (('aac-lc','opus','flac') if kind=='audio' else ('h264','hevc','av1','vp9')))
                    or track.get('containerHint')!=container or 'initializationResourceId' in track
                    or track.get('source')!={'resourceId':resources[0].get('id')} or resources[0].get('integrity',{}).get('algorithm')!='sha256'):
                    raise RuntimeError('Standalone playback requires one supported required scalar track with SHA-256')
            elif indexed_mp4 or tail_mp4:
                tracks=current.get('tracks',[]);resources=current.get('resources',[])
                if not (self.tail_mp4_supported if tail_mp4 else self.indexed_mp4_supported):
                    raise RuntimeError('Player lacks '+('tail-index MP4' if tail_mp4 else 'ordinary fast-start MP4')+' playback; update the player')
                if len(tracks)!=2 or {t.get('kind') for t in tracks}!={'video','audio'} or len(resources)!=1 or 'segmentCatalog' in current:
                    raise RuntimeError('Ordinary MP4 requires two logical views and one scalar resource')
                if resources[0].get('length') is None:
                    raise RuntimeError('Ordinary MP4 requires a known source length')
                if any(t.get('containerHint')!=('mp4-tail' if tail_mp4 else 'mp4-muxed') or not t.get('required') or 'initializationResourceId' in t or t.get('source')!={'resourceId':resources[0].get('id')} or t.get('codecHint') not in (None,'','h264' if t.get('kind')=='video' else 'aac-lc') for t in tracks):
                    raise RuntimeError('Ordinary MP4 requires shared scalar AVC/AAC views without external initialization')
                if resources[0].get('integrity',{}).get('algorithm')!='sha256':
                    raise RuntimeError('Ordinary MP4 playback requires SHA-256')
            elif muxed_mp4 or muxed_webm:
                tracks=current.get('tracks',[]);resources=current.get('resources',[])
                label='muxed WebM' if muxed_webm else 'muxed fMP4'
                hint='webm-muxed' if muxed_webm else 'fmp4-muxed'
                video=next((t.get('codecHint') for t in tracks if t.get('kind')=='video'),None) or ('vp9' if muxed_webm else 'h264')
                audio=next((t.get('codecHint') for t in tracks if t.get('kind')=='audio'),None) or ('opus' if muxed_webm else 'aac-lc')
                vorbis=muxed_webm and audio=='vorbis'
                mp4_opus=muxed_mp4 and audio=='opus'
                if mp4_opus and (not any(t.get('kind')=='video' and t.get('codecHint')==video for t in tracks) or 'growing-muxed-fmp4-'+video+'-opus' not in self.muxed_mp4_opus_modes):
                    raise RuntimeError('Player lacks this shared fMP4 Opus pair or its explicit video hint; update the player')
                if vorbis and (not any(t.get('kind')=='video' and t.get('codecHint')==video for t in tracks) or 'growing-muxed-webm-'+video+'-vorbis' not in self.muxed_vorbis_modes):
                    raise RuntimeError('Player lacks this shared WebM Vorbis pair or its explicit video hint; update the player')
                if not vorbis and not mp4_opus and audio!=('opus' if muxed_webm else 'aac-lc'):
                    raise RuntimeError('Unsupported muxed audio codec')
                if muxed_webm and not vorbis and video=='vp8' and not self.muxed_webm_vp8_supported:
                    raise RuntimeError('Player lacks muxed WebM VP8/Opus playback; update the player')
                if muxed_webm and not vorbis and video=='av1' and not self.muxed_webm_av1_supported:
                    raise RuntimeError('Player lacks muxed WebM AV1/Opus playback; update the player')
                if muxed_mp4 and video not in ('h264','hevc','av1','vp9'):
                    raise RuntimeError('Unsupported muxed fMP4 video codec')
                if muxed_mp4 and not mp4_opus and video=='vp9' and not self.muxed_vp9_mp4_supported:
                    raise RuntimeError('Player lacks muxed fMP4 VP9/AAC-LC playback; update the player')
                if muxed_mp4 and not mp4_opus and video=='av1' and not self.muxed_av1_mp4_supported:
                    raise RuntimeError('Player lacks muxed fMP4 AV1/AAC-LC playback; update the player')
                if muxed_mp4 and not mp4_opus and video=='hevc' and not self.muxed_hevc_mp4_supported:
                    raise RuntimeError('Player lacks muxed fMP4 HEVC/AAC-LC playback; update the player')
                if muxed_webm and video not in ('vp8','vp9','av1'):
                    raise RuntimeError('Unsupported muxed WebM video codec')
                if not vorbis and not mp4_opus and not (self.muxed_webm_vp8_supported if muxed_webm and not vorbis and video=='vp8' else self.muxed_webm_av1_supported if muxed_webm and not vorbis and video=='av1' else self.muxed_webm_supported if muxed_webm else self.muxed_vp9_mp4_supported if video=='vp9' else self.muxed_av1_mp4_supported if video=='av1' else self.muxed_hevc_mp4_supported if video=='hevc' else self.muxed_mp4_supported):
                    raise RuntimeError('Player lacks '+label+' playback; update the player')
                if len(tracks)!=2 or {t.get('kind') for t in tracks}!={'video','audio'} or len(resources)!=1 or 'segmentCatalog' in current:
                    raise RuntimeError(label+' requires two logical views and one scalar resource')
                if any(t.get('containerHint')!=hint or not t.get('required') or 'initializationResourceId' in t or t.get('source')!={'resourceId':resources[0].get('id')} or t.get('codecHint') not in (None,'',video if t.get('kind')=='video' else audio) for t in tracks):
                    raise RuntimeError(label+' requires shared scalar codec views without external initialization')
                if resources[0].get('integrity',{}).get('algorithm')!='sha256':
                    raise RuntimeError(label+' playback requires SHA-256')
            elif growing_ts:
                tracks=current.get('tracks',[]);resources=current.get('resources',[])
                video=next((t.get('codecHint') or 'h264' for t in tracks if t.get('kind')=='video'),None)
                paired=any(t.get('kind')=='audio' for t in tracks)
                audio=next((t.get('codecHint') or 'aac-lc' for t in tracks if t.get('kind')=='audio'),'video')
                separate=len(resources)==2
                old_profile=not separate and (video,audio)==('h264','aac-lc')
                if old_profile:
                    if not self.growing_ts_supported:
                        raise RuntimeError('Player lacks growing MPEG-TS AVC/AAC playback; update the player')
                else:
                    if self.growing_ts_codecs is None:
                        try:
                            self.growing_ts_codecs=self.client.request(dict(version=1,action='growingTsCodecCapabilities'))
                        except ApiError as error:
                            if error.code not in ('invalid_request','unknown_session'):
                                raise
                            raise RuntimeError('Player lacks extended growing MPEG-TS playback; update the player') from error
                    cap=self.growing_ts_codecs
                    profile=f'growing-{"separate-" if separate else ""}mpegts-{video}-{audio}'
                    if (not isinstance(cap,dict) or cap.get('version')!=1 or cap.get('containerHint')!='mpegts-growing'
                            or profile not in cap.get('profiles',[])
                            or separate and cap.get('independentTrackEof') is not True):
                        raise RuntimeError('Player lacks this growing MPEG-TS profile')
                if (len(tracks)!=(2 if paired else 1) or len(resources) not in (1,2) or 'segmentCatalog' in current
                        or separate and not paired
                        or {t.get('kind') for t in tracks}!=({'video','audio'} if paired else {'video'})):
                    raise RuntimeError('Growing MPEG-TS requires a video and at most one audio view of a scalar resource')
                resource_ids={r.get('id') for r in resources}
                declared=[t.get('source',{}).get('resourceId') for t in tracks]
                if set(declared)!=resource_ids or any(
                       t.get('containerHint')!='mpegts-growing' or not t.get('required') or 'initializationResourceId' in t
                       or t.get('source')!={'resourceId':declared[i]} or not old_profile and not t.get('codecHint')
                       for i,t in enumerate(tracks)):
                    raise RuntimeError('Growing MPEG-TS requires scalar views without external initialization')
                if any(r.get('integrity',{}).get('algorithm')!='sha256' for r in resources):
                    raise RuntimeError('Growing MPEG-TS playback requires SHA-256')
            elif mux_ts_segments:
                if len(segment_tracks)!=2 or any(t.get('containerHint')!='mpegts-muxed' for t in segment_tracks):
                    raise RuntimeError('Muxed MPEG-TS requires two logical TS views over shared resources')
                if not self.mux_ts_supported or any(t.get('codecHint') not in (None,'','h264' if t.get('kind')=='video' else 'aac-lc') for t in segment_tracks):
                    raise RuntimeError('Player lacks the muxed MPEG-TS AVC/AAC playback profile; update the player')
                if 'segmentCatalog' in current and not self.mux_ts_catalog_supported:
                    raise RuntimeError('Player lacks the paged muxed MPEG-TS playback profile; update the player')
                if not all('integrity' in r for r in current.get('resources',[])):
                    raise RuntimeError('Muxed MPEG-TS playback requires SHA-256 for every resource')
            elif ts_segments:
                if len(segment_tracks)!=2 or any(t.get('containerHint')!='mpegts' for t in segment_tracks):
                    raise RuntimeError('Segmented MPEG-TS requires separate TS video and audio tracks')
                if not self.ts_segments_supported or any(t.get('codecHint') not in (None,'','h264' if t.get('kind')=='video' else 'aac-lc') for t in segment_tracks):
                    raise RuntimeError('Player lacks the segmented MPEG-TS AVC/AAC playback profile; update the player')
                if 'segmentCatalog' in current and not self.ts_catalog_supported:
                    raise RuntimeError('Player lacks the paged MPEG-TS playback profile; update the player')
                if not all('integrity' in r for r in current.get('resources',[])):
                    raise RuntimeError('MPEG-TS playback requires SHA-256 for every resource')
            elif webm_segments:
                if len(segment_tracks)!=2 or any(t.get('containerHint')!='webm' for t in segment_tracks):
                    raise RuntimeError('Segmented WebM requires separate WebM video and audio tracks')
                video=next((t.get('codecHint') for t in segment_tracks if t.get('kind')=='video'),None)
                audio=next((t.get('codecHint') for t in segment_tracks if t.get('kind')=='audio'),None)
                if not self.webm_segments_supported or audio not in (None,'','opus') or (video and 'segmented-webm-'+video+'-opus' not in self.webm_segment_profiles):
                    raise RuntimeError('Player lacks the requested segmented WebM/Opus playback profile; update the player')
                if 'segmentCatalog' in current and not self.webm_catalog_supported:
                    raise RuntimeError('Player lacks the paged WebM catalog playback profile; update the player')
            else:
                if 'segmentCatalog' in current and not self.catalog_supported:
                    raise RuntimeError('Player lacks the paged fMP4 catalog playback profile; update the player')
                if any('segments' in t.get('source',{}) for t in current.get('tracks',[])) and not self.segments_supported:
                    raise RuntimeError('Player lacks the segmented fMP4 playback profile; update the player')
                opus_requested=any(t.get('kind')=='audio' and t.get('codecHint')=='opus' for t in segment_tracks)
                audio_codec='opus' if opus_requested else 'aac-lc'
                for codec in ('hevc','av1','vp9'):
                    if any(t.get('kind')=='video' and t.get('codecHint')==codec for t in segment_tracks) and 'segmented-fmp4-'+codec+'-'+audio_codec not in self.segment_profiles:
                        raise RuntimeError('Player lacks the segmented '+codec.upper()+'/'+audio_codec+' playback profile; update the player')
                if opus_requested:
                    video=next((t.get('codecHint') for t in segment_tracks if t.get('kind')=='video'),None)
                    profiles=['segmented-fmp4-'+video+'-opus'] if video in ('h264','hevc','av1','vp9') else [p for p in self.segment_profiles if p.endswith('-opus')]
                    if not profiles or not any(p in self.segment_profiles for p in profiles):
                        raise RuntimeError('Player lacks the requested segmented Opus playback profile; update the player')
            if any('integrity' in r for r in current.get('resources',[])) and not self.integrity_supported:
                raise RuntimeError('Player lacks SHA-256 resource integrity; update the player')
            if self.last is not None:
                if any(current[key]!=self.last[key] for key in ('sessionId','generation')) or current['writer']['instanceId']!=self.last['writer']['instanceId']:
                    raise ValueError('Writer generation changed; create a new preview')
                old_revision=counter(self.last['revision'])
                if revision<old_revision or (revision==old_revision and current!=self.last):raise ValueError('Stale or conflicting revision')
                if revision==old_revision and self.started:return self.heartbeat()
            state=current['writer']['state']
            if state in {'failed','cancelled'}:
                self.last=current;self.closed=True
                if self.started:
                    if state=='failed':return self._command('error',message='Writer failed')
                    return self.close()
                return dict(version=1,ok=True,active=False,released=not self.uncertain,state=state)
            if not self.started:
                self.last=current
                if not all(track.get('initializationReady') for track in current['tracks'] if track.get('required')):
                    return dict(version=1,ok=True,active=False,state='waiting-initialization')
                self.uncertain=True
                try:
                    reply=self.client.start(current,title=self.title,activate=self.activate,replace=self.replace,session_directory=self.directory,track_reader=True)
                except ApiError as error:
                    if error.code in {'waiting_initialization','waiting-index'}:
                        self.uncertain=False
                        return dict(version=1,ok=True,active=False,state='waiting-index' if error.code=='waiting-index' else 'waiting-initialization',reason=str(error))
                    raise
                reader=reply.get('readerId')
                if not isinstance(reader,str) or len(reader)!=32 or any(c not in '0123456789abcdef' for c in reader):raise RuntimeError('Missing reader ID; retain files and recover the reader')
                if reply.get('generation')!=current['generation'] or reply.get('writerInstanceId')!=current['writer']['instanceId']:raise RuntimeError('Unexpected writer incarnation; retain files')
                self.reader_id=reader;self.started=True;self.uncertain=False
                actual=counter(reply['revision'])
                if actual>revision:raise ValueError('Player already has a newer revision')
                if actual<revision:reply=self.client.update(current,complete=state=='complete',reader_id=reader)
            else:reply=self.client.update(current,complete=state=='complete',reader_id=self.reader_id)
            self.last=current;return reply

    def heartbeat(self):
        with self.lock:
            if self.closed or not self.started:return dict(version=1,ok=True,active=False,state='detached' if self.closed else 'waiting-initialization')
            return self.status() if self.last['writer']['state']=='complete' else self._command('heartbeat')

    def status(self):
        with self.lock:
            if self.receipt is not None:return copy.deepcopy(self.receipt)
            if not self.started:return dict(version=1,ok=True,active=False,released=not self.uncertain,state='start-uncertain' if self.uncertain else 'not-started')
            return self._command('status')

    def close(self,timeout: float=2):
        with self.lock:
            self.closed=True
            if self.receipt is not None:return copy.deepcopy(self.receipt)
            if not self.started:return dict(version=1,ok=True,active=False,released=not self.uncertain,state='start-uncertain' if self.uncertain else 'detached')
            reply=self.client.release_reader(self.reader_id,timeout)
            if reply.get('released') is True:
                self.receipt=copy.deepcopy(reply)
                try:self.client.forget_reader(self.reader_id)
                except (OSError,RuntimeError):pass
            return reply
