%% SPDX-License-Identifier: Apache-2.0
-module(library_client).
-behaviour(application).
-behaviour(gen_server).
-export([start/2,stop/1,init/1,handle_call/3,handle_cast/2,handle_info/2]).

start(normal,[]) ->
    true = lists:keymember(value_library,1,application:which_applications()),
    undefined = application_controller:get_master(value_library),
    {ok,[]} = application:get_key(value_library,mod),
    undefined = code:is_loaded(value_library),
    10100 = value_library:sum(lists:seq(1,100)),
    "/capsule/lib/value_library-1/ebin/value_library.beam" = code:which(value_library),
    {ok,Pid} = gen_server:start_link({local,?MODULE},?MODULE,[],[]),
    343400 = lists:sum([gen_server:call(Pid,{sum,lists:seq(1,N)}) || N <- lists:seq(1,100)]),
    io:format("library_client ready sum=10100 calls=100 checksum=343400 master=none~n",[]),
    {ok,Pid}.

stop(_) -> ok.
init([]) -> {ok,0}.
handle_call({sum,Values},_,Count) -> {reply,value_library:sum(Values),Count+1}.
handle_cast(_,State) -> {noreply,State}.
handle_info(_,State) -> {noreply,State}.
