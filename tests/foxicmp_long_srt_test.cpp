#include "shared/progressivesubtitles.h"
#include <iomanip>
#include <iostream>
#include <iterator>
#include <stdexcept>

using namespace foxicmp::progressive;
static unsigned checks = 0;
static void expect(bool condition, const char* name) {
    if (!condition) throw std::runtime_error(name);
    ++checks;
}
static std::string clockAt(uint64_t ms) {
    std::ostringstream out;
    out<<std::setfill('0')<<std::setw(2)<<(ms/3600000)<<':'<<std::setw(2)<<((ms/60000)%60)
       <<':'<<std::setw(2)<<((ms/1000)%60)<<','<<std::setw(3)<<(ms%1000);
    return out.str();
}
static std::string cue(unsigned id, uint64_t start, const std::string& text) {
    return std::to_string(id)+"\n"+clockAt(start)+" --> "+clockAt(start+900)+"\n"+text+"\n\n";
}
static void rejected(const std::string& value, int64_t duration, const char* name) {
    try { CheckedSrt(value,duration); }
    catch (const std::exception&) { ++checks;return; }
    throw std::runtime_error(name);
}
static size_t clocks(const std::string& text) {
    size_t count=0,at=0;
    while((at=text.find(" --> ",at))!=std::string::npos){++count;at+=5;}
    return count;
}
int main(int argc, char** argv) {
    try {
        const auto simple=cue(1,0,"Hello");
        expect(CheckedSrt(simple,10000000)==simple,"ordinary SRT changed");
        const auto rolling=cue(1,0,"\n[Music]")+cue(2,1000,"")+cue(3,2000,"caption\n\nsecond line");
        const auto normalized=CheckedSrt(rolling,30000000);
        expect(clocks(normalized)==3,"timed events lost");
        expect(normalized.find("00:00:00,000 --> 00:00:00,900\n[Music]")!=std::string::npos,"leading blank text lost");
        expect(normalized.find("caption\n \nsecond line")!=std::string::npos,"internal blank lost text");
        expect(CheckedSrt(normalized,30000000)==normalized,"normalization not idempotent");
        std::string large;
        for(unsigned i=0;i<6000;++i)large+=cue(i+1,i*1000,std::string(100,'x'));
        expect(large.size()>524288,"large fixture too small");
        expect(CheckedSrt(large,60000000000LL)==large,"long captions lost content or clocks");
        std::string boundary;
        for(unsigned i=0;i<MaxSrtCues;++i)boundary+=cue(i+1,i*1000,"x");
        expect(clocks(CheckedSrt(boundary,700000000000LL))==MaxSrtCues,"max cue boundary rejected");
        rejected(boundary+cue(unsigned(MaxSrtCues+1),MaxSrtCues*1000,"x"),700000000000LL,"cue overflow accepted");
        rejected(std::string(MaxSrtBytes+1,'x'),10000000,"byte overflow accepted");
        rejected(std::string(MaxSrtLines+1,'\n'),10000000,"line overflow accepted");
        rejected(cue(1,0,std::string(4097,'x')),10000000,"long line accepted");
        rejected(cue(1,0,""),10000000,"all-empty captions accepted");
        rejected(cue(1,0,"hello\rworld"),10000000,"bare CR accepted");
        rejected(cue(1,0,std::string("\xc0\xaf",2)),10000000,"invalid UTF-8 accepted");
        rejected(cue(1,0,std::string("a\0b",3)),10000000,"NUL accepted");
        rejected(cue(1,1000,"a")+cue(2,0,"b"),30000000,"decreasing timestamps accepted");
        rejected(cue(1,2000,"a"),10000000,"out-of-duration cue accepted");
        rejected("1\n00:00:00,000 --> 00:00:00,000\ntext\n\n",10000000,"zero duration accepted");
        rejected("invalid\n00:00:00,000 --> 00:00:00,900\ntext\n\n",10000000,"invalid index accepted");
        if(argc>1) {
            std::ifstream input(argv[1],std::ios::binary);
            if(!input)throw std::runtime_error("cannot read real SRT");
            const std::string original((std::istreambuf_iterator<char>(input)),{});
            const auto real=CheckedSrt(original,73400000000LL);
            expect(clocks(original)>4096,"real fixture is not long");
            expect(clocks(real)==clocks(original),"real cue clocks lost");
            expect(CheckedSrt(real,73400000000LL)==real,"real normalization not idempotent");
            std::cout<<"real_cues="<<clocks(real)<<" real_bytes="<<original.size()<<" ";
        }
        std::cout<<"checks="<<checks<<" PASS\n";
        return 0;
    } catch(const std::exception& error) {
        std::cerr<<error.what()<<'\n';return 1;
    }
}
